# KOMBA Factory – lokale Spracherkennung (B-07). Fest mitgeliefert, nur Lesen einer WAV-Datei.
# Windows Desktop Speech (System.Speech, SAPI) arbeitet vollständig offline. Ausgabe: JSON auf stdout.
param([Parameter(Mandatory = $true)][string]$Wav, [string]$Culture = "de-DE", [switch]$List)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$recs = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
if ($List) {
  $arr = @($recs | ForEach-Object { [pscustomobject]@{ culture = $_.Culture.Name; name = $_.Name; id = $_.Id } })
  ConvertTo-Json -InputObject $arr -Compress
  exit 0
}
$info = $recs | Where-Object { $_.Culture.Name -eq $Culture } | Select-Object -First 1
if (-not $info) { [pscustomobject]@{ error = "Kein Offline-Erkenner für $Culture installiert" } | ConvertTo-Json -Compress; exit 3 }
$eng = New-Object System.Speech.Recognition.SpeechRecognitionEngine($info)
$eng.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
$eng.SetInputToWaveFile($Wav)
$parts = @(); $conf = @()
while ($true) {
  # Am Dateiende meldet die Engine „keine Audioeingabe“ statt null: dann ist die Aufnahme vollständig gelesen
  try { $r = $eng.Recognize() } catch [System.InvalidOperationException] { break }
  if ($null -eq $r) { break }
  $parts += $r.Text; $conf += $r.Confidence
}
$eng.Dispose()
$avg = if ($conf.Count) { ($conf | Measure-Object -Average).Average } else { 0 }
[pscustomobject]@{ text = ($parts -join " "); confidence = [math]::Round($avg, 3); segments = $parts.Count; recognizer = $info.Name; culture = $info.Culture.Name } | ConvertTo-Json -Compress
