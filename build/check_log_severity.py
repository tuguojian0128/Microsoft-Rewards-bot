"""Check displayed severity without starting a GUI, browser, or account task."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gui'))
from runner import classify

cases = {
    '[WARN] 主接口请求失败，正在重试一次': 'warn',
    '[DEBUG] 主接口请求失败，改用备用接口': 'info',
    '[INFO] 备用接口已恢复，之前请求失败': 'info',
    '[ERROR] 获取仪表板数据失败': 'error',
    '[WARN] 部分任务未获得积分 | pointsGained=0': 'warn',
    '[INFO] UrlReward 完成 | pointsGained=10': 'ok',
    '\x1b[33m[WARN]\x1b[0m 请求失败，正在重试': 'warn',
    '[WARNING] 请求失败，等待重试': 'warn',
    '启动失败': 'error',
    '警告：未找到浏览器': 'warn',
    '启动成功': 'ok',
}
for line, expected in cases.items():
    actual = classify(line)
    assert actual == expected, (line, expected, actual)
print(f'Log severity passed: {len(cases)} cases, explicit levels and unstructured messages.')
