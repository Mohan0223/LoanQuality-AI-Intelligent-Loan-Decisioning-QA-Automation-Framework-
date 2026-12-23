[CmdletBinding()]
param()

# Read-only planning checks. This script does not approve a phase or test the app.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$requiredFiles = @(
    'README.md',
    'PROJECT_STATE.md',
    'CHANGELOG.md',
    'documentation/planning/00-phase-0.md',
    'documentation/planning/01-requirements.md',
    'documentation/planning/02-domain-design.md',
    'documentation/planning/03-qa-strategy.md',
    'documentation/planning/04-delivery-plan.md',
    'documentation/planning/05-architecture.md',
    'documentation/architecture/adr-0001-modular-monolith.md',
    'documentation/rtm/requirements-traceability.csv',
    'scripts/verify-phase0.ps1'
)

foreach ($relativePath in $requiredFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $projectRoot $relativePath) -PathType Leaf)) {
        throw "Required planning file is missing: $relativePath"
    }
}

$requirementsPath = Join-Path $projectRoot 'documentation/planning/01-requirements.md'
$requirementsText = Get-Content -LiteralPath $requirementsPath -Raw -Encoding UTF8
$declarations = [regex]::Matches(
    $requirementsText,
    '(?m)^\|\s*((?:BIZ-\d{3})|(?:FR-[A-Z]+-\d{3})|(?:NFR-\d{3}))\s*\|'
)
$requirementIds = @($declarations | ForEach-Object { $_.Groups[1].Value })
if ($requirementIds.Count -eq 0) {
    throw 'No requirement declarations found.'
}
$duplicateIds = @($requirementIds | Group-Object | Where-Object { $_.Count -gt 1 })
if ($duplicateIds.Count -gt 0) {
    throw "Duplicate requirement declarations: $($duplicateIds.Name -join ', ')"
}

$rtmPath = Join-Path $projectRoot 'documentation/rtm/requirements-traceability.csv'
$rtmRows = @(Import-Csv -LiteralPath $rtmPath -Encoding UTF8)
if ($rtmRows.Count -eq 0) {
    throw 'RTM contains no requirement mappings.'
}
$requiredColumns = @(
    'RequirementID', 'RequirementDescription', 'RequirementPriority', 'Module',
    'Release', 'AcceptanceCriteria', 'PlannedScenario', 'ManualTestCaseIDs',
    'AutomatedTestCaseIDs', 'ImplementationStatus', 'TestDesignStatus',
    'ExecutionStatus', 'CoverageStatus', 'DefectReferences', 'Evidence'
)
foreach ($column in $requiredColumns) {
    if ($column -notin $rtmRows[0].PSObject.Properties.Name) {
        throw "RTM column is missing: $column"
    }
}
$duplicateRows = @($rtmRows | Group-Object RequirementID | Where-Object { $_.Count -gt 1 })
if ($duplicateRows.Count -gt 0) {
    throw "Duplicate RTM rows: $($duplicateRows.Name -join ', ')"
}
$rtmIds = @($rtmRows | ForEach-Object { $_.RequirementID })
$missingIds = @($requirementIds | Where-Object { $_ -notin $rtmIds })
$unknownIds = @($rtmIds | Where-Object { $_ -notin $requirementIds })
if ($missingIds.Count -gt 0 -or $unknownIds.Count -gt 0) {
    throw "RTM mismatch. Missing: $($missingIds -join ', '). Unknown: $($unknownIds -join ', ')."
}

foreach ($row in $rtmRows) {
    foreach ($column in @('RequirementDescription', 'RequirementPriority', 'Module', 'Release', 'AcceptanceCriteria', 'PlannedScenario', 'ManualTestCaseIDs', 'AutomatedTestCaseIDs')) {
        if ([string]::IsNullOrWhiteSpace($row.$column)) {
            throw "Empty $column for $($row.RequirementID)"
        }
    }
    if ($row.ImplementationStatus -eq 'PLANNED') {
        if ($row.TestDesignStatus -ne 'PLANNED_SCENARIO' -or
            $row.ExecutionStatus -ne 'NOT_RUN' -or
            $row.CoverageStatus -ne 'PLANNED_NOT_VERIFIED' -or
            -not [string]::IsNullOrWhiteSpace($row.Evidence)) {
            throw "Unsupported evidence/status for a planned requirement: $($row.RequirementID)"
        }
    } elseif ($row.ImplementationStatus -eq 'PARTIAL') {
        if ($row.TestDesignStatus -ne 'PARTIAL' -or
            $row.ExecutionStatus -ne 'PARTIAL' -or
            $row.CoverageStatus -ne 'PARTIAL_NOT_ACCEPTED' -or
            [string]::IsNullOrWhiteSpace($row.Evidence)) {
            throw "Partial implementation needs scoped execution evidence: $($row.RequirementID)"
        }
        $evidencePath = [System.IO.Path]::GetFullPath((Join-Path $projectRoot $row.Evidence))
        if (-not $evidencePath.StartsWith($projectRoot + '\', [System.StringComparison]::OrdinalIgnoreCase) -or
            -not (Test-Path -LiteralPath $evidencePath -PathType Leaf)) {
            throw "Missing or out-of-project RTM evidence: $($row.RequirementID)"
        }
    } else {
        throw "Unsupported requirement status: $($row.RequirementID)"
    }
    if (-not [string]::IsNullOrWhiteSpace($row.DefectReferences)) {
        throw "A defect reference needs an implemented defect record: $($row.RequirementID)"
    }
}

$markdownFiles = @($requiredFiles | Where-Object { $_.EndsWith('.md') })
$additionalMarkdown = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'documentation') -Recurse -File -Filter '*.md' | ForEach-Object { $_.FullName.Substring($projectRoot.Length + 1) })
$markdownFiles = @(@($markdownFiles + $additionalMarkdown) | ForEach-Object { $_.Replace('\', '/') } | Sort-Object -Unique)
$checkedLinks = 0
$mermaidBlocks = 0
$rootPrefix = $projectRoot.TrimEnd([char[]]'\/') + [System.IO.Path]::DirectorySeparatorChar
foreach ($relativePath in $markdownFiles) {
    $filePath = Join-Path $projectRoot $relativePath
    $markdown = Get-Content -LiteralPath $filePath -Raw -Encoding UTF8
    $fences = [regex]::Matches($markdown, '(?m)^```').Count
    if ($fences % 2 -ne 0) {
        throw "Unbalanced Markdown code fences: $relativePath"
    }
    $mermaidBlocks += [regex]::Matches($markdown, '(?m)^```mermaid\s*$').Count
    $links = [regex]::Matches($markdown, '\[[^\]]+\]\((?<target>[^)]+)\)')
    foreach ($link in $links) {
        $target = $link.Groups['target'].Value.Trim().Trim([char[]]'<>')
        if ($target -match '^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|#)') {
            continue
        }
        $target = ($target -split '#', 2)[0]
        $target = [System.Uri]::UnescapeDataString($target)
        $resolvedPath = [System.IO.Path]::GetFullPath((Join-Path (Split-Path $filePath -Parent) $target))
        if (-not $resolvedPath.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Planning link leaves project root: $relativePath -> $target"
        }
        if (-not (Test-Path -LiteralPath $resolvedPath)) {
            throw "Broken local Markdown link: $relativePath -> $target"
        }
        $checkedLinks++
    }
}
if ($mermaidBlocks -eq 0) {
    throw 'No editable Mermaid diagrams found.'
}

$businessCount = @($requirementIds | Where-Object { $_ -like 'BIZ-*' }).Count
$functionalCount = @($requirementIds | Where-Object { $_ -like 'FR-*' }).Count
$nonFunctionalCount = @($requirementIds | Where-Object { $_ -like 'NFR-*' }).Count
Write-Output "PASS: $($requiredFiles.Count) required files; $businessCount business, $functionalCount functional, $nonFunctionalCount non-functional requirements."
$partialCount = @($rtmRows | Where-Object { $_.ImplementationStatus -eq 'PARTIAL' }).Count
$plannedCount = $rtmRows.Count - $partialCount
Write-Output "PASS: $($rtmRows.Count) unique RTM rows; $plannedCount planned/NOT_RUN; $partialCount partial with scoped evidence."
Write-Output "PASS: $checkedLinks local links; balanced code fences; $mermaidBlocks Mermaid source blocks."
Write-Output 'LIMIT: Diagram rendering, business acceptance and application behavior are not verified by this script.'
