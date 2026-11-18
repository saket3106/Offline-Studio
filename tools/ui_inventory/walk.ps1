# PARITY B1: read-only UI Automation walk of one top-level window. Observation only: no clicks, no input, no injection.
# Uses the .NET UIAutomationClient that ships with Windows PowerShell 5.1 (no packages to install).
# Usage: powershell -NoProfile -File walk.ps1 -Process "ChatGPT" [-Title "substring"] [-Depth 40] -Out tree.json
param(
  [string]$Process = "",
  [string]$Title = "",
  [long]$Handle = 0,
  [int]$Depth = 40,
  [Parameter(Mandatory = $true)][string]$Out
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]

function Find-Window {
  if ($Handle -ne 0) { return $AE::FromHandle([IntPtr]$Handle) }
  $candidates = @(Get-Process | Where-Object { $_.MainWindowHandle -ne 0 })
  if ($Process) { $candidates = @($candidates | Where-Object { $_.ProcessName -like $Process }) }
  if ($Title) { $candidates = @($candidates | Where-Object { $_.MainWindowTitle -like "*$Title*" }) }
  if ($candidates.Count -eq 0) { throw "No window matches -Process '$Process' -Title '$Title'" }
  return $AE::FromHandle($candidates[0].MainWindowHandle)
}

$root = Find-Window
$cr = New-Object System.Windows.Automation.CacheRequest
$cr.TreeScope = [System.Windows.Automation.TreeScope]::Subtree
$cr.TreeFilter = [System.Windows.Automation.Automation]::ControlViewCondition
$cr.AutomationElementMode = [System.Windows.Automation.AutomationElementMode]::None
$props = @(
  $AE::ControlTypeProperty, $AE::NameProperty, $AE::AutomationIdProperty, $AE::ClassNameProperty,
  $AE::HelpTextProperty, $AE::AcceleratorKeyProperty, $AE::AccessKeyProperty, $AE::IsEnabledProperty,
  $AE::IsOffscreenProperty, $AE::IsKeyboardFocusableProperty, $AE::HasKeyboardFocusProperty,
  $AE::BoundingRectangleProperty, $AE::LocalizedControlTypeProperty,
  [System.Windows.Automation.TogglePattern]::ToggleStateProperty,
  [System.Windows.Automation.ValuePattern]::ValueProperty,
  [System.Windows.Automation.ExpandCollapsePattern]::ExpandCollapseStateProperty,
  [System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty
)
foreach ($p in $props) { $cr.Add($p) }
$cached = $null
$push = $cr.Activate()
try { $cached = $root.GetUpdatedCache($cr) } finally { $push.Dispose() }

$NotSupported = [System.Windows.Automation.AutomationElement]::NotSupported
function Get-Prop($el, $prop) {
  try { $v = $el.GetCachedPropertyValue($prop, $true) } catch { return $null }
  if ($v -eq $NotSupported) { return $null }
  return $v
}

$rows = New-Object System.Collections.Generic.List[object]
$stack = New-Object System.Collections.Generic.Stack[object]
$stack.Push(@($cached, 0, -1))
while ($stack.Count -gt 0) {
  $item = $stack.Pop(); $el = $item[0]; $level = $item[1]; $parent = $item[2]
  $id = $rows.Count
  $ct = Get-Prop $el $AE::ControlTypeProperty
  $rect = Get-Prop $el $AE::BoundingRectangleProperty
  $toggle = Get-Prop $el ([System.Windows.Automation.TogglePattern]::ToggleStateProperty)
  $expand = Get-Prop $el ([System.Windows.Automation.ExpandCollapsePattern]::ExpandCollapseStateProperty)
  $row = [ordered]@{
    id = $id; parent = $parent; depth = $level
    role = if ($ct) { $ct.ProgrammaticName -replace '^ControlType\.', '' } else { $null }
    localizedRole = Get-Prop $el $AE::LocalizedControlTypeProperty
    name = Get-Prop $el $AE::NameProperty
    automationId = Get-Prop $el $AE::AutomationIdProperty
    className = Get-Prop $el $AE::ClassNameProperty
    helpText = Get-Prop $el $AE::HelpTextProperty
    acceleratorKey = Get-Prop $el $AE::AcceleratorKeyProperty
    accessKey = Get-Prop $el $AE::AccessKeyProperty
    value = Get-Prop $el ([System.Windows.Automation.ValuePattern]::ValueProperty)
    enabled = Get-Prop $el $AE::IsEnabledProperty
    offscreen = Get-Prop $el $AE::IsOffscreenProperty
    focusable = Get-Prop $el $AE::IsKeyboardFocusableProperty
    focused = Get-Prop $el $AE::HasKeyboardFocusProperty
    checked = if ($null -ne $toggle) { "$toggle" } else { $null }
    expanded = if ($null -ne $expand) { "$expand" } else { $null }
    selected = Get-Prop $el ([System.Windows.Automation.SelectionItemPattern]::IsSelectedProperty)
    bbox = if ($rect -and -not $rect.IsEmpty -and -not [double]::IsInfinity($rect.X)) { @([int]$rect.X, [int]$rect.Y, [int]$rect.Width, [int]$rect.Height) } else { $null }
  }
  $rows.Add($row)
  if ($level -lt $Depth) {
    $children = $el.CachedChildren
    if ($children) { for ($i = $children.Count - 1; $i -ge 0; $i--) { $stack.Push(@($children[$i], ($level + 1), $id)) } }
  }
}
$json = ConvertTo-Json -InputObject @($rows.ToArray()) -Depth 4 -Compress
[System.IO.File]::WriteAllText($Out, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Output ("elements={0}" -f $rows.Count)
