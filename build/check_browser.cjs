const path = require('path');
const root = path.resolve(process.argv[2]);
const timer = setTimeout(()=>{console.error('Browser launch check timed out');process.exit(1)},60000);
process.env.PLAYWRIGHT_BROWSERS_PATH = path.join(root, 'ms-playwright');
require(path.join(root, 'node_modules/impit'));
(async () => {
 const {chromium} = require(path.join(root, 'node_modules/patchright'));
 const browser = await chromium.launch({headless:true, executablePath:chromium.executablePath()});
 const page = await browser.newPage();
 await page.setContent('<title>bundled-browser-ok</title>');
 if(await page.title() !== 'bundled-browser-ok') throw Error('Browser smoke test failed');
 console.log('Bundled browser launch OK:', await browser.version());
 await browser.close();
 clearTimeout(timer);
})().catch(e=>{console.error(e);process.exit(1)});
