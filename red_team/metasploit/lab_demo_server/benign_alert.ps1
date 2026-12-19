# ==============================================================================
# Medical Terminal Security Project - Scenario A: Benign Fileless Demo Script
# Safety notice:
#   Strictly for isolated VirtualBox internal network (Medical_Lab_Net).
#   Pure ASCII source (UTF-8 Base64 text) to avoid PowerShell 5.1 irm Latin-1
#   mojibake when Python http.server sends no charset header.
#   Read-only: no network callbacks, no file writes, no persistence, no changes.
# ==============================================================================

function Decode-Utf8Base64([string]$b64) {
    return [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b64))
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$hostname = $env:COMPUTERNAME
$userName = $env:USERNAME
$now = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

$title = "Medical Lab - Fileless HID Demo (Benign)"
$line1 = Decode-Utf8Base64 "W01FRElDQUxfTEFCX0RFTU9dIOaooeaTrOeEoeaqlOahiOiomOaGtumrlOi8ieWFpeaIkOWKn++8gQ=="
$line2 = Decode-Utf8Base64 "6Iul5pyq5ZWf55So6Ziy56am57O757Wx77yM6Yar55mC57WC56uv5bey5pa85pW456eS5YWn6YGt5o6l566h44CC"
$lHost = Decode-Utf8Base64 "5Li75qmf5ZCN56ix77ya"
$lUser = Decode-Utf8Base64 "55uu5YmN5biz6Jmf77ya"
$lTime = Decode-Utf8Base64 "6Ke455m85pmC6ZaT77ya"

$message = "$line1`r`n`r`n$line2`r`n`r`n$lHost$hostname`r`n$lUser$userName`r`n$lTime$now"

Write-Host "==========================================================" -ForegroundColor Red
Write-Host $message -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Red

try {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        $message,
        $title,
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Warning
    ) | Out-Null
} catch {
    # Console output remains visible if WinForms is unavailable
}
