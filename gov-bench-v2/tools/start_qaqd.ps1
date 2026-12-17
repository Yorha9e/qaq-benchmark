$root = '<QAQ_ROOT>/gov-bench-v2'
$exe = Join-Path $root 'tools\bin\qaqd.exe'
$config = Join-Path $root 'qaqd.toml'
$seed = Join-Path $root 'seed'
$stdout = Join-Path $root 'results\qaqd-8098.stdout.log'
$stderr = Join-Path $root 'results\qaqd-8098.stderr.log'
$pidFile = Join-Path $root 'results\qaqd-8098.pid'
$p = Start-Process -FilePath $exe -ArgumentList @('-config', $config, '-seed', $seed) -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
Set-Content -Path $pidFile -Value $p.Id
Write-Output $p.Id
