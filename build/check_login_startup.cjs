// Regression checks use local fixtures only; no real Microsoft account or credentials.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { applyEnvOverrides } = require('../dist/util/ConfigEnvOverrides');
const { validateConfig } = require('../dist/util/Validator');
const { waitForRewardsDashboard, waitForManualVerification, inspectRewardsPage,
    rewardsPageFailure, pageLocation } = require('../dist/browser/RewardsPage');
const { Login } = require('../dist/browser/auth/Login');

async function main() {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mrs-startup-'));
    try {
        const configFile = path.join(tmp, 'config.json');
        const example = JSON.parse(fs.readFileSync(path.join(__dirname, '../config.example.json')));
        for (const headless of [false, true]) {
            fs.writeFileSync(configFile, JSON.stringify({ ...example, headless }));
            applyEnvOverrides(configFile, {});
            const config = validateConfig(JSON.parse(fs.readFileSync(configFile)));
            assert.equal(config.headless, headless, 'saved headless choice must survive validation and overrides');
        }
        applyEnvOverrides(configFile, { CONFIG_HEADLESS: 'false' });
        assert.equal(JSON.parse(fs.readFileSync(configFile)).headless, false);
        assert.equal(pageLocation('https://login.live.com/ppsecure/post.srf?token=secret'),
            'https://login.live.com/ppsecure/post.srf');

        const appRoot = path.resolve(process.argv[2]);
        process.env.PLAYWRIGHT_BROWSERS_PATH = path.join(appRoot, 'ms-playwright');
        const { chromium } = require(path.join(appRoot, 'node_modules/patchright'));
        const browser = await chromium.launch({ headless: true, executablePath: chromium.executablePath() });
        try {
            const page = await browser.newPage();
            await page.route('**/*', route => route.fulfill({
                contentType: 'text/html', body: '<title>Login fixture</title><main>Sign in</main>'
            }));

            // Delayed client rendering must not be mistaken for failed login.
            await page.goto('https://rewards.bing.com/earn');
            await page.evaluate(() => setTimeout(() => {
                document.body.innerHTML = '<div id="dailyset">Dashboard</div>';
            }, 100));
            await waitForRewardsDashboard(page, { headless: true, initialTimeout: 2000,
                onManualLogin: () => assert.fail('unexpected manual-login prompt') });

            // A login redirect without a verification control must not claim that a captcha is present.
            await page.goto('https://login.live.com/ppsecure/post.srf?token=secret');
            let falsePrompt = false;
            const loginReady = await waitForRewardsDashboard(page, { headless: false, initialTimeout: 100,
                onManualLogin: () => { falsePrompt = true; } });
            assert.equal(loginReady, false);
            assert.equal(falsePrompt, false, 'a plain login redirect is not proof of a verification challenge');

            // Only a visible code-entry control should show a manual-verification message.
            await page.route('https://login.live.com/verify', route => route.fulfill({
                contentType: 'text/html', body: '<input name="otc"><button>Submit code</button>'
            }));
            await page.goto('https://login.live.com/verify');
            let challengePrompt = '';
            const challengeReady = await waitForRewardsDashboard(page, { headless: false, initialTimeout: 100,
                manualTimeout: 2000, onManualLogin: message => {
                    challengePrompt = message;
                    void page.goto('https://rewards.bing.com/earn').then(() =>
                        page.setContent('<title>Rewards</title><section id="dailyset">Ready</section>'));
                } });
            assert.equal(challengeReady, true);
            assert.match(challengePrompt, /检测到登录验证码/);

            // New layouts can expose account data without a dailyset section.
            await page.goto('https://rewards.bing.com/earn');
            await page.setContent('<script type="application/json">{"availablePoints":0}</script>');
            assert.equal(await waitForRewardsDashboard(page, { headless: true, initialTimeout: 2000, onManualLogin() {} }), true);

            await page.setContent('<main>Rewards</main><input name="otc" style="display:none">');
            let hiddenPrompt = false;
            assert.equal(await waitForRewardsDashboard(page, { headless: false, initialTimeout: 100,
                onManualLogin: () => { hiddenPrompt = true; } }), false);
            assert.equal(hiddenPrompt, false, 'hidden verification controls must not prompt the user');
            assert.equal((await inspectRewardsPage(page)).kind, 'rewards');
            assert.match(rewardsPageFailure(await inspectRewardsPage(page)), /页面加载或解析兼容问题/);

            // A rendered Rewards page with no recognized data is a parser warning, not a captcha.
            const { default: BrowserFunc } = require('../dist/browser/BrowserFunc');
            const bootstrapWarnings = [];
            const bot = {
                config: { headless: true }, isMobile: false, nextActions: {},
                logger: { info() {}, error() {}, warn: (_mobile, _tag, message) => bootstrapWarnings.push(message) },
                browser: { react: {
                    buildId: () => null, routerStateTree: () => ({}),
                    snapshotPage: () => ({ offers: [], reportable: [], streaks: [],
                        streakProtection: null, account: { availablePoints: null } })
                } },
                reactSnapshots: { mobile: null, desktop: null }
            };
            const func = new BrowserFunc(bot);
            func.dismissRewardsWelcomeDialog = async () => {};
            func.fetchBootstrapHtml = async () => '<html><title>Rewards page without dashboard data</title></html>';
            func.resolveActionIds = async () => ({});
            const originalCwd = process.cwd();
            process.chdir(tmp);
            try {
                await assert.rejects(func.bootstrap(page), error =>
                    error.message.includes('未检测到可见的验证码输入框') && error.message.includes('页面加载或解析兼容问题'));
                assert.ok(!bootstrapWarnings.some(message => /请在浏览器中完成登录或验证/.test(message)));
            } finally {
                process.chdir(originalCwd);
            }

            // Allow a delayed parser retry without relabeling it as a verification challenge.
            await page.route('https://rewards.bing.com/earn', route => route.fulfill({
                contentType: 'text/html',
                body: '<title>Rewards</title><script type="application/json">{"availablePoints":42}</script>'
            }));
            bot.config.headless = false;
            let snapshotReads = 0;
            bot.browser.react.snapshotPage = () => ({ offers: [], reportable: [], streaks: [],
                streakProtection: null, account: { availablePoints: ++snapshotReads > 1 ? 42 : null } });
            process.chdir(tmp);
            try {
                await func.bootstrap(page);
                assert.equal(bot.reactSnapshot.account.availablePoints, 42);
                assert.equal(snapshotReads, 2);
            } finally {
                process.chdir(originalCwd);
            }

            // GUI has no terminal: leave the code-entry page for the user, without clicking Back.
            const loginMessages = [];
            const login = new Login({ config: { headless: false }, isMobile: true,
                logger: { debug() {}, warn: (_mobile, _tag, message) => loginMessages.push(message) } });
            for (const [state, markup, selector] of [
                ['OTP_CODE_ENTRY', '<div data-testid="codeEntry"><input></div>', '[data-testid="codeEntry"]'],
                ['EMAIL_VERIFICATION_INPUT', '<input id="proof-confirmation-email-input">', '#proof-confirmation-email-input'],
                ['2FA_TOTP', '<input name="otc">', '[name="otc"]']
            ]) {
                await page.setContent(markup);
                await page.evaluate(selector => setTimeout(() => document.querySelector(selector).remove(), 150), selector);
                assert.equal(await login.handleState(state, page, {}), true);
            }
            assert.equal(loginMessages.length, 3);
            await page.setContent('<input id="verification">');
            await assert.rejects(waitForManualVerification(page, '#verification', () => {}, 100), /登录验证超时/);
        } finally {
            await browser.close();
        }
        console.log('Startup regression checks passed: config, delayed dashboard, manual login, safe errors, new layout.');
    } finally {
        fs.rmSync(tmp, { recursive: true, force: true });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
