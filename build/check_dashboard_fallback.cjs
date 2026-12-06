// Local response fixtures only: never sends requests or reads saved account data.
const assert = require('node:assert/strict');
const { default: BrowserFunc } = require('../dist/browser/BrowserFunc');
const { URLs } = require('../dist/constants/urls');

function flyout(limited = false) {
    return {
        userInfo: {
            isRewardsUser: true,
            balance: 123,
            profile: { attributes: limited ? {
                rbs: '1', SerpBotScore_upd: 'fixture', AdsBotScore_upd: 'fixture'
            } : {} }
        },
        flyoutResult: {
            userStatus: {
                isRewardsUser: true,
                availablePoints: 123,
                counters: {
                    PCSearch: [{ pointProgressMax: 90 }],
                    DailyPoint: [{ pointProgressMax: limited ? 90 : 120 }],
                    ActivityAndQuiz: [{ pointProgressMax: limited ? 0 : 30 }]
                }
            }
        }
    };
}

function fixture(primary) {
    const logs = [];
    const requests = [];
    const state = { data: flyout(), error: null };
    const bot = {
        currentAccountEmail: 'first@outlook.test',
        isMobile: true,
        fingerprint: { headers: {} },
        cookies: { mobile: [], desktop: [] },
        logger: Object.fromEntries(['debug', 'info', 'warn', 'error'].map(level => [
            level, (_mobile, _tag, message) => logs.push({ level, message })
        ])),
        http: { request: async ({ url }) => {
            requests.push(url);
            if (url === URLs.rewards.userInfoApi) {
                if (primary instanceof Error) throw primary;
                return { data: primary ?? {}, headers: {} };
            }
            assert.equal(url, URLs.bing.rewardsFlyoutUserInfo);
            if (state.error) throw state.error;
            return { data: state.data, headers: {} };
        } }
    };
    return { bot, state, logs, requests, func: new BrowserFunc(bot) };
}

async function main() {
    const primaryData = { dashboard: { userWarnings: [] }, profile: { attributes: {} } };
    const direct = fixture(primaryData);
    assert.equal(await direct.func.getDashboardData(), primaryData);
    assert.deepEqual(direct.requests, [URLs.rewards.userInfoApi]);
    assert.equal(direct.logs.some(log => /备用接口/.test(log.message)), false);

    const fallback = fixture();
    for (let i = 0; i < 3; i++) {
        assert.equal((await fallback.func.getDashboardData()).dashboard.userStatus.availablePoints, 123);
    }
    assert.equal(fallback.requests.filter(url => url === URLs.rewards.userInfoApi).length, 2);
    assert.equal(fallback.logs.filter(log => log.level === 'info' && /已通过 Bing/.test(log.message)).length, 1);
    assert.equal(fallback.logs.filter(log => ['warn', 'error'].includes(log.level)).length, 0);

    fallback.state.data = flyout(true);
    await fallback.func.getDashboardData();
    const restrictedWarnings = fallback.logs.filter(log => log.level === 'warn').length;
    assert.ok(restrictedWarnings > 0, 'real restriction indicators must remain visible');
    assert.ok(fallback.logs.some(log => log.level === 'warn' && /疑似受限=true/.test(log.message)));
    assert.ok(fallback.logs.some(log => log.level === 'warn' && /Fraud_UserWarning_BotScore_UX/.test(log.message)));
    await fallback.func.getDashboardData();
    assert.equal(fallback.logs.filter(log => log.level === 'warn').length, restrictedWarnings,
        'unchanged restriction state must not flood every balance query');

    fallback.state.data = flyout();
    await fallback.func.getDashboardData();
    assert.ok(fallback.logs.some(log => log.level === 'info' && /疑似受限=false/.test(log.message)));
    fallback.state.data = flyout(true);
    await fallback.func.getDashboardData();
    assert.ok(fallback.logs.filter(log => log.level === 'warn').length > restrictedWarnings,
        'a restriction returning after recovery must warn again');

    fallback.state.data = flyout();
    fallback.bot.currentAccountEmail = 'second@outlook.test';
    await fallback.func.getDashboardData();
    fallback.bot.isMobile = false;
    await fallback.func.getDashboardData();
    assert.equal(fallback.requests.filter(url => url === URLs.rewards.userInfoApi).length, 6,
        'fallback choice and logs must be independent for each account and platform');
    assert.equal(fallback.logs.filter(log => log.level === 'info' && /已通过 Bing/.test(log.message)).length, 3);

    fallback.state.error = new Error('fixture: backup connection unavailable');
    await assert.rejects(fallback.func.getDashboardData(), /backup connection unavailable/);
    assert.ok(fallback.logs.some(log => log.level === 'error' && /均失败/.test(log.message)));

    const invalid = fixture(new Error('fixture: primary connection unavailable'));
    invalid.state.data = { isError: true, errorMessage: 'fixture: invalid account data' };
    await assert.rejects(invalid.func.getDashboardData(), /invalid account data/);
    assert.ok(invalid.logs.some(log => log.level === 'error'));
    assert.equal(invalid.logs.some(log => /已通过 Bing/.test(log.message)), false,
        'invalid or incomplete backup data must never be announced as successful');
    console.log('Dashboard fallback passed: primary, fallback, repeated queries, restrictions, account/platform isolation, and real failures.');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
