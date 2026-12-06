import type { BrowserFingerprintWithHeaders } from 'fingerprint-generator'

// 桌面 Chromium 窗口最小宽度约 500px。固定手机视口小于它时，窗口右侧会留下未渲染区域。
export function fitVisibleMobileViewport(
    original: BrowserFingerprintWithHeaders,
    isMobile: boolean,
    headless: boolean
): BrowserFingerprintWithHeaders {
    const screen = original.fingerprint.screen
    if (!isMobile || headless || screen.width >= 500) return original
    const width = 500
    return {
        ...original,
        fingerprint: {
            ...original.fingerprint,
            screen: {
                ...screen,
                width,
                availWidth: width,
                innerWidth: width,
                outerWidth: width,
                clientWidth: width
            }
        }
    }
}
