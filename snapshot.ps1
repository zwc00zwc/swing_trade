$ErrorActionPreference = 'Stop'
$key = [Environment]::GetEnvironmentVariable('HITHINK_FINANCE_API_KEY', 'User')
if ([string]::IsNullOrWhiteSpace($key)) { throw '请先在 https://fuyao.aicubes.cn/admin/ 获取并配置用户级 API Key' }

$url = 'https://fuyao.aicubes.cn/api/a-share/prices/snapshot?thscodes=600519.SH'
try {
    $r = Invoke-WebRequest -Method Get -Uri $url -Headers @{'X-api-key' = $key} -MaximumRedirection 0 -TimeoutSec 15 -UseBasicParsing
} catch {
    throw "请求失败，HTTP 状态 $([int]$_.Exception.Response.StatusCode)（0 表示未收到响应）"
}
$body = $r.Content | ConvertFrom-Json
if ($r.StatusCode -ne 200 -or $body.code -ne 0) { throw "HTTP $($r.StatusCode), code=$($body.code)" }
$quote = $body.data.item | Where-Object thscode -eq '600519.SH'
if (!$quote -or !$body.data.timestamp) { throw '缺少目标行情或时间戳' }
$time = [DateTimeOffset]::FromUnixTimeMilliseconds($body.data.timestamp).ToOffset([TimeSpan]::FromHours(8))
"HTTP $($r.StatusCode), code=$($body.code), $time"
$quote | Select-Object thscode, last_price, price_change_ratio_pct
