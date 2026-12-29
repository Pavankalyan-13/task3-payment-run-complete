$path = "out/2026-11-C2/bank_credit_2026-11-C2.txt"
$bytes = [System.IO.File]::ReadAllBytes($path)
$text = [System.Text.Encoding]::ASCII.GetString($bytes)
$lines = $text.Split("`r`n", [System.StringSplitOptions]::None)
$records = $lines | Where-Object { $_ -ne "" }
if ($lines[-1] -ne "") { throw "Final line does not end with CRLF." }
if ($records.Count -eq 0) { throw "Bank file is empty." }
foreach ($line in $records) {
    if ($line.Length -ne 80) { throw "Found a line with length $($line.Length), expected 80." }
}
$withoutCrlf = $text.Replace("`r`n", "")
if ($withoutCrlf.Contains("`n") -or $withoutCrlf.Contains("`r")) { throw "Found a bare CR or LF." }
Write-Host "Bank file valid: $($records.Count) lines, all 80 characters, CRLF endings."
