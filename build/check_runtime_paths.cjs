// Runs against the real packaged modules when an app resource directory is provided.
// All accounts, files, and diagnostics in this check are disposable local fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

async function scenario(root, data, mode) {
    const { getDataRoot } = require(path.join(root, 'dist/util/RuntimePaths'));
    assert.equal(getDataRoot(), mode === 'cwd' ? process.cwd() : data);
    const { Logger } = require(path.join(root, 'dist/logging/Logger'));
    const output = [];
    const warnings = [];
    const original = { log: console.log, warn: console.warn, error: console.error };
    console.log = (...args) => output.push(args.join(' '));
    console.warn = (...args) => warnings.push(args.join(' '));
    console.error = (...args) => assert.fail(`Unexpected error: ${args.join(' ')}`);
    try {
        const logs = path.join(data, 'logs');
        const now = new Date();
        const date = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
        if (mode === 'mkdir-denied') fs.writeFileSync(logs, 'fixture: a file prevents directory creation');
        if (mode === 'append-denied') fs.mkdirSync(path.join(logs, `${date}.log`), { recursive: true });
        const logger = new Logger({ config: { debugLogs: true, webhook: {} }, userData: { userName: 'fixture' } });
        for (let i = 0; i < 3; i++) logger.info('main', 'PATH-CHECK', `fixture message ${i}`);
        assert.equal(output.length, 3, 'console/GUI logs must continue even when file output is unavailable');
        if (mode.endsWith('denied')) {
            assert.equal(warnings.length, 1, 'filesystem failure must warn once without flooding every log line');
            assert.match(warnings[0], /文件日志暂不可用/);
            assert.ok(!warnings[0].includes('\n'), 'filesystem error must not dump a stack into every GUI log');
            return;
        }
        assert.equal(warnings.length, 0);
        const content = fs.readFileSync(path.join(logs, `${date}.log`), 'utf8');
        for (let i = 0; i < 3; i++) assert.ok(content.includes(`fixture message ${i}`));
        assert.equal(fs.existsSync(path.join(process.cwd(), 'logs')), mode === 'cwd');

        // Settings, run state, sessions, diagnostics and optional auth all share the same data root.
        const config = JSON.parse(fs.readFileSync(path.join(root, 'config.example.json'), 'utf8'));
        config.headless = false;
        fs.writeFileSync(path.join(data, 'config.json'), JSON.stringify(config));
        fs.writeFileSync(path.join(data, '.env'), 'ACCOUNT_1_EMAIL=runtime-path@outlook.test\n');
        const { loadConfig, loadAccounts } = require(path.join(root, 'dist/util/Load'));
        assert.equal(loadConfig().headless, false);
        assert.equal(loadAccounts()[0].email, 'runtime-path@outlook.test');
        const { resolveConfigPath } = require(path.join(root, 'dist/util/ConfigSync'));
        assert.equal(resolveConfigPath(), path.join(data, 'config.json'));
        const { markRunSucceeded } = require(path.join(root, 'dist/util/Humanize'));
        markRunSucceeded();
        assert.ok(fs.existsSync(path.join(logs, 'last-success.txt')));
        const { saveResolvedRegion, closeSessionStore } = require(path.join(root, 'dist/util/SessionStore'));
        try {
            saveResolvedRegion('sessions', 'runtime-path@outlook.test', 'CN');
            assert.ok(fs.existsSync(path.join(data, 'sessions/sessions.db')));
        } finally { closeSessionStore(); }
        const { resolveClawBotAuthFile } = require(path.join(root, 'dist/util/ClawBotClient'));
        assert.equal(resolveClawBotAuthFile(), path.join(data, 'clawbot-auth.json'));
        const { errorDiagnostic, unknownPageDiagnostic } = require(path.join(root, 'dist/util/ErrorDiagnostic'));
        const page = { isClosed: () => false, content: async () => '<title>fixture</title>',
            screenshot: async () => Buffer.from('fixture screenshot'),
            url: () => 'https://rewards.bing.com/earn?token=fixture-only' };
        await errorDiagnostic(page, new Error('fixture error'));
        const diagnostic = await unknownPageDiagnostic(page, { platform: 'desktop' });
        assert.ok(diagnostic.startsWith(path.join(data, 'diagnostics') + path.sep));
        const metadata = JSON.parse(fs.readFileSync(path.join(diagnostic, 'metadata.json'), 'utf8'));
        assert.equal(metadata.url, 'https://rewards.bing.com/earn');
    } finally { Object.assign(console, original); }
}

async function main() {
    if (process.argv[2] === '--scenario') {
        await scenario(process.argv[3], process.argv[4], process.argv[5]);
        return;
    }
    const root = path.resolve(process.argv[2] || path.join(__dirname, '..'));
    const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'mrs-runtime-paths-')));
    try {
        for (const mode of ['data', 'cwd', 'mkdir-denied', 'append-denied']) {
            const cwd = path.join(tmp, mode, 'work');
            const data = mode === 'cwd' ? cwd : path.join(tmp, mode, 'user-data');
            fs.mkdirSync(cwd, { recursive: true });
            fs.mkdirSync(data, { recursive: true });
            const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('ACCOUNT_')));
            if (mode === 'cwd') delete env.MRS_DATA_DIR;
            else env.MRS_DATA_DIR = data;
            const child = spawnSync(process.execPath, [__filename, '--scenario', root, data, mode],
                { cwd, env, encoding: 'utf8', timeout: 30000 });
            assert.equal(child.status, 0, `${mode}: ${child.error || ''}\n${child.stdout}\n${child.stderr}`);
        }
        console.log('Runtime paths passed: packaged file logging, data-dir/cwd, config, sessions, diagnostics, run state and single failure warning.');
    } finally { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
