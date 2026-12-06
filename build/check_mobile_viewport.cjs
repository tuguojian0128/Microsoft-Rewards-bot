const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { fitVisibleMobileViewport } = require('../dist/browser/Viewport');
const { closeSessionStore } = require('../dist/util/SessionStore');
const { FingerprintGenerator } = require('fingerprint-generator');

async function main() {
    const root = path.resolve(process.argv[2]);
    process.env.PLAYWRIGHT_BROWSERS_PATH = path.join(root, 'ms-playwright');
    const BrowserFactory = require('../dist/browser/Browser').default;
    const sample = new FingerprintGenerator().getFingerprint({ devices: ['mobile'], operatingSystems: ['android'] });
    Object.assign(sample.fingerprint.screen, {
        width: 412, availWidth: 412, innerWidth: 412, clientWidth: 412, outerWidth: 412,
        height: 750, availHeight: 750, innerHeight: 750, clientHeight: 750, outerHeight: 750,
        devicePixelRatio: 1
    });
    assert.equal(fitVisibleMobileViewport(sample, true, false).fingerprint.screen.width, 500);
    assert.equal(sample.fingerprint.screen.width, 412, 'saved geometry must not be mutated');
    assert.equal(fitVisibleMobileViewport(sample, true, true), sample, 'headless mode keeps phone viewport');
    assert.equal(fitVisibleMobileViewport(sample, false, false), sample, 'desktop mode is unchanged');
    const wide = structuredClone(sample);
    wide.fingerprint.screen.width = 600;
    assert.equal(fitVisibleMobileViewport(wide, true, false), wide);

    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mrs-viewport-'));
    let context;
    try {
        const bot = { isMobile: true,
            config: { headless: false, browserChannel: 'chromium', sessionPath: tmp, globalTimeout: 5000 },
            accountLocale: { locale: 'zh-CN', acceptLanguage: 'zh-CN', acceptedLocales: ['zh-CN'] },
            utils: { stringToNumber: Number },
            logger: { info() {}, warn() {}, error() {}, debug() {} } };
        const factory = new BrowserFactory(bot);
        factory.generateFingerprint = async () => sample;
        ({ context } = await factory.createBrowser({ email: 'fixture@outlook.test',
            proxy: { url: '', port: 0 }, saveFingerprint: { mobile: false, desktop: false } }));
        const page = await context.newPage();
        await page.setContent('<meta name="viewport" content="width=device-width,initial-scale=1">' +
            '<style>html,body{margin:0;min-height:100%;background:#181c29;color:white;font:18px sans-serif}' +
            'main{padding:24px;box-sizing:border-box}</style><main><h1>页面宽度验证</h1>' +
            '<p>移动端页面填满浏览器内容区域</p></main>');
        const cdp = await context.newCDPSession(page);
        const targetId = (await cdp.send('Target.getTargetInfo')).targetInfo.targetId;
        const { bounds } = await cdp.send('Browser.getWindowForTarget', { targetId });
        const viewport = page.viewportSize();
        const dimensions = await page.evaluate(() => ({ innerWidth, clientWidth: document.documentElement.clientWidth }));
        assert.equal(viewport.width, 500);
        assert.equal(dimensions.clientWidth, viewport.width);
        assert.equal(dimensions.innerWidth, viewport.width);
        assert.ok(bounds.width - viewport.width <= 24,
            `unpainted horizontal gap remains: window=${bounds.width}, viewport=${viewport.width}`);
        console.log('Visible mobile viewport passed:', JSON.stringify({ viewport, dimensions, bounds }));
    } finally {
        const browser = context?.browser();
        await context?.close();
        await browser?.close();
        closeSessionStore();
        await fs.promises.rm(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
