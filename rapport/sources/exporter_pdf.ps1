# exporter_pdf.ps1 — met à jour les champs d'un .docx (table des matières, listes, numéros) avec Word,
# l'enregistre puis l'exporte en PDF (signets des titres). Affiche la pagination des grandes parties.
#   powershell -ExecutionPolicy Bypass -File rapport\sources\exporter_pdf.ps1 <fichier.docx> <fichier.pdf> [titre1;titre2;...]
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf,
    [string]$Reperes = ""
)
$ErrorActionPreference = "Stop"
$Docx = (Resolve-Path $Docx).Path
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx, $false, $false)
    $doc.Fields.Update() | Out-Null
    foreach ($t in $doc.TablesOfContents) { $t.Update() | Out-Null }
    foreach ($t in $doc.TablesOfFigures) { $t.Update() | Out-Null }
    $doc.Repaginate()
    foreach ($t in $doc.TablesOfContents) { $t.UpdatePageNumbers() | Out-Null }
    foreach ($t in $doc.TablesOfFigures) { $t.UpdatePageNumbers() | Out-Null }
    $doc.Save()
    $total = $doc.ComputeStatistics(2)
    Write-Output "Pages : $total"
    if ($Reperes -ne "") {
        foreach ($titre in $Reperes.Split(";")) {
            $r = $doc.Content
            $f = $r.Find
            $f.ClearFormatting()
            $f.Text = $titre
            $f.MatchCase = $true
            $trouve = $false
            while ($f.Execute()) {
                if ($r.Paragraphs(1).OutlineLevel -le 3) { $trouve = $true; break }
                $r.Collapse(0)
            }
            if ($trouve) { Write-Output ("{0} : page {1}" -f $titre, $r.Information(3)) }
            else { Write-Output ("{0} : introuvable" -f $titre) }
        }
    }
    $doc.ExportAsFixedFormat($Pdf, 17, $false, 0, 0, 1, 1, 0, $true, $true, 1, $true, $true, $false)
    $doc.Close($false)
    Write-Output "PDF : $Pdf"
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
