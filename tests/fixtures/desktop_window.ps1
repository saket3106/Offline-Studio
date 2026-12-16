# A classic Windows program for the Studio Live tests; runs on a hidden desktop only.
Add-Type -AssemblyName System.Windows.Forms
$f = New-Object Windows.Forms.Form; $f.Text = 'Rows - Native'; $f.Width = 500; $f.Height = 420
$status = New-Object Windows.Forms.Label; $status.Text = 'Ready'; $status.Top = 5; $status.Left = 5; $status.Width = 300
$name = New-Object Windows.Forms.TextBox; $name.AccessibleName = 'Name'; $name.Top = 30; $name.Left = 5; $name.Width = 200
$list = New-Object Windows.Forms.ListBox; $list.Top = 60; $list.Left = 5; $list.Width = 250; $list.Height = 200
1..200 | ForEach-Object { [void]$list.Items.Add("Row $_") }
$clean = New-Object Windows.Forms.Button; $clean.Text = 'Clean up'; $clean.Top = 280; $clean.Left = 5
$clean.Add_Click({ if ([Windows.Forms.MessageBox]::Show($f, 'Delete all rows permanently?', 'Clean up', 'YesNo') -eq 'Yes') { $status.Text = 'All rows deleted' } })
$f.Controls.AddRange(@($status, $name, $list, $clean))
$f.Add_Shown({ [Console]::Out.WriteLine([int64]$f.Handle); [Console]::Out.Flush() })
$t = New-Object Windows.Forms.Timer; $t.Interval = 90000; $t.Add_Tick({ $f.Close() }); $t.Start()
[Windows.Forms.Application]::Run($f)
