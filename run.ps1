$batches = @(
    @(1, 10), @(11, 20), @(21, 30), @(31, 40),
    @(41, 50), @(51, 60), @(61, 70), @(71, 80),
    @(81, 90), @(91, 100), @(101, 110), @(111, 120),
    @(121, 130), @(131, 139)
)

$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$total = $batches.Count
$current = 0

foreach ($batch in $batches) {
    $current++
    $start = $batch[0]
    $end   = $batch[1]
    Write-Host "[$current/$total] Crawling pages $start to $end..."
    & $python crawler.py $start $end
    Write-Host "[$current/$total] Done: recruit_${start}_${end}.json"
    if ($current -lt $total) { Start-Sleep -Seconds 5 }
}

Write-Host ""
Write-Host "=== All done! ==="
Get-ChildItem recruit_*.json | Select-Object Name, Length
