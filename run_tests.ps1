$p = Start-Process -FilePath ".\hoste\Scripts\python.exe" -ArgumentList "qa_all_tests.py" -RedirectStandardOutput "qa_out.txt" -RedirectStandardError "qa_err.txt" -NoNewWindow -PassThru
Wait-Process -Id $p.Id -Timeout 900 -ErrorAction SilentlyContinue
if (-not $p.HasExited) { Write-Output "STILL RUNNING"; Stop-Process -Id $p.Id }
Get-Content qa_out.txt
Write-Output "---STDERR (last 40)---"
Get-Content qa_err.txt | Select-Object -Last 40
