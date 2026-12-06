const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { MicrosoftRewardsBot } = require('../dist/index');

async function main() {
    const originalCwd = process.cwd();
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mrs-status-'));
    fs.copyFileSync(path.join(__dirname, '../config.example.json'), path.join(tmp, 'config.json'));
    process.chdir(tmp);
    const originalExit = process.exit;
    const exitCodes = [];
    process.exit = code => { exitCodes.push(code); };
    try {
        const bot = new MicrosoftRewardsBot();
        bot.config.clusters = 1;
        bot.config.webhook = {};
        bot.logger = { info() {}, warn() {}, debug() {}, error() {} };
        const account = { email: 'fixture@outlook.test', geoLocale: 'CN', langCode: 'zh-CN',
            proxy: { url: '', port: 0, proxyHttp: false, username: '', password: '' } };
        bot.Main = async () => { throw new Error('fixture: dashboard missing'); };
        const failedStats = await bot.runTasks([account], Date.now());
        assert.equal(failedStats[0].success, false);
        assert.equal(exitCodes.pop(), 1, 'failed account must produce a nonzero exit');

        bot.Main = async () => ({ initialPoints: 0, collectedPoints: 0 });
        await bot.runTasks([account], Date.now());
        assert.equal(exitCodes.pop(), 0, 'successful zero-point run must still succeed');

        // Verify that the worker forwards account failure to the master via its exit code.
        const originalOn = process.on;
        let onMessage;
        process.on = function (event, listener) {
            if (event === 'message') onMessage = listener;
            else originalOn.call(this, event, listener);
            return this;
        };
        try { bot.runWorker(Date.now()); } finally { process.on = originalOn; }
        bot.runTasks = async () => failedStats;
        await onMessage({ chunk: [account], runStartTime: Date.now() });
        assert.equal(exitCodes.pop(), 1);
        console.log('Run status passed: account failure, success with zero points, worker failure exit.');
    } finally {
        process.exit = originalExit;
        process.chdir(originalCwd);
        fs.rmSync(tmp, { recursive: true, force: true });
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
