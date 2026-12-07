import path from 'node:path'

// GUI 显式传入用户数据目录；CLI 保持在当前工作目录存储数据。
// 安装目录可能只读，或位于 macOS AppTranslocation 中，不能用来保存运行数据。
export function getDataRoot(): string {
    const override = process.env.MRS_DATA_DIR?.trim()
    return path.resolve(override || process.cwd())
}
