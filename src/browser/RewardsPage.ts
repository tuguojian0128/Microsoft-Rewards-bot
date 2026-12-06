import type { Page } from 'patchright'

export interface RewardsPageState {
    kind: 'verification' | 'login' | 'rewards' | 'other'
    location: string
    title: string
}

export async function inspectRewardsPage(page: Page): Promise<RewardsPageState> {
    const details = await page.evaluate(() => {
        const visible = (selector: string) => [...document.querySelectorAll(selector)].some(element => {
            const node = element as HTMLElement
            const rect = node.getBoundingClientRect()
            const style = getComputedStyle(node)
            return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none'
        })
        return {
            host: location.hostname.toLowerCase(),
            title: document.title.replace(/\s+/g, ' ').slice(0, 120),
            verification: visible([
                '#proof-confirmation-email-input', 'input[name="otc"]',
                '[data-testid="codeEntry"] input', '[data-testid="proof-confirmation"] input',
                'iframe[src*="captcha" i]', 'iframe[title*="captcha" i]',
                '#enforcementFrame', '[data-testid*="captcha" i]'
            ].join(',')),
            login: visible('input[type="password"], input#usernameEntry, input[name="loginfmt"]')
        }
    })
    const loginHost = ['login.live.com', 'login.microsoftonline.com', 'account.live.com'].includes(details.host)
    return {
        kind: details.verification ? 'verification'
            : loginHost || details.login ? 'login'
              : details.host === 'rewards.bing.com' ? 'rewards' : 'other',
        location: pageLocation(page.url()),
        title: details.title
    }
}

export function rewardsPageFailure(state: RewardsPageState): string {
    const reason = state.kind === 'verification'
        ? '检测到登录验证控件，但验证尚未完成。请在浏览器中完成页面提示。'
        : state.kind === 'login'
          ? '当前仍停留在登录页面，尚未完成登录；未检测到可见的验证码输入框。'
          : state.kind === 'rewards'
            ? 'Microsoft Rewards 页面已打开，但活动/余额数据未被程序识别；未检测到可见的验证码输入框，可能是页面加载或解析兼容问题。'
            : '当前未停留在 Microsoft Rewards 首页，未取得账户数据；未检测到可见的验证码输入框。'
    return `${reason} 当前页面：${state.location}；页面标题：${state.title || '无'}。`
}

export function pageLocation(raw: string): string {
    try {
        const url = new URL(raw)
        // 登录 URL 的查询串可能含有会话令牌，只记录站点和路径。
        return `${url.origin}${url.pathname}`
    } catch {
        return '未知页面'
    }
}

export async function waitForManualVerification(
    page: Page,
    selector: string,
    onWait: (message: string) => void,
    timeout = 120000
): Promise<void> {
    onWait('需要登录验证，请在浏览器页面中手动输入验证码或完成确认，程序最多等待两分钟。')
    await page.bringToFront().catch(() => {})
    try {
        await page.locator(selector).first().waitFor({ state: 'hidden', timeout })
    } catch (error) {
        if (page.isClosed()) throw new Error('浏览器窗口已关闭，登录验证未完成。')
        if (error instanceof Error && error.name === 'TimeoutError') {
            throw new Error('等待浏览器中的人工登录验证超时，请重试并完成页面提示。')
        }
        throw error
    }
}

export async function waitForRewardsDashboard(
    page: Page,
    options: {
        headless: boolean
        onManualLogin: (message: string) => void
        initialTimeout?: number
        manualTimeout?: number
    }
): Promise<boolean> {
    const ready = async (timeout: number): Promise<boolean> => {
        try {
            await page.waitForFunction(
                () => {
                    if (location.hostname !== 'rewards.bing.com') return false
                    if (document.querySelector('#dailyset')) return true
                    // 兼容不使用 dailyset 元素、但已返回账户数据的新布局。
                    const scripts = [...document.scripts].map(script => script.textContent || '').join('\n')
                    return /"availablePoints"\s*:\s*\d+/.test(scripts.replace(/\\"/g, '"'))
                },
                null,
                { timeout }
            )
            return true
        } catch (error) {
            if (page.isClosed()) throw new Error('浏览器窗口已关闭，登录未完成。')
            if (!(error instanceof Error) || error.name !== 'TimeoutError') throw error
            return false
        }
    }

    if (await ready(options.initialTimeout ?? 15000)) return true

    const pageState = await inspectRewardsPage(page)

    if (!options.headless && pageState.kind === 'verification') {
        options.onManualLogin(
            `检测到登录验证码或确认页面，请在浏览器中完成。页面：${pageLocation(page.url())}。完成后程序继续。`
        )
        await page.bringToFront().catch(() => {})
        return ready(options.manualTimeout ?? 120000)
    }

    return false
}
