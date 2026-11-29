"""Fixed PowerShell queries. Constants only: nothing is ever interpolated into them.

Every query reads (Get-*); none changes state. Windows PowerShell 5.1 syntax, which ships
with Windows 10 and 11. Failed queries are listed in `errors` with whether access was denied.
"""

_PRELUDE = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$r = @{ errors = @() }
function Try-Read($key, [scriptblock]$block) {
  try { $r[$key] = @(& $block) }
  catch {
    $denied = "$($_.CategoryInfo.Category)" -eq 'PermissionDenied' -or
      "$($_.Exception.NativeErrorCode)" -eq 'AccessDenied' -or
      $_.Exception -is [UnauthorizedAccessException] -or
      $_.Exception.HResult -eq -2147217405
    $r.errors += @{ source = $key; denied = [bool]$denied }
  }
}
function Cim($class, $ns = 'root/cimv2') { Get-CimInstance -Namespace $ns -ClassName $class }
"""
_END = "\nConvertTo-Json -InputObject $r -Depth 4 -Compress\n"


def _script(body: str) -> str:
    return _PRELUDE + body + _END


SYSTEM = _script(r"""
Try-Read computer { Cim Win32_ComputerSystem |
  Select-Object Manufacturer, Model, SystemSKUNumber, TotalPhysicalMemory }
Try-Read product { Cim Win32_ComputerSystemProduct |
  Select-Object Version, UUID, IdentifyingNumber }
Try-Read bios { Cim Win32_BIOS | Select-Object SerialNumber, SMBIOSBIOSVersion }
Try-Read board { Cim Win32_BaseBoard | Select-Object Manufacturer, Product, SerialNumber }
Try-Read slots { Cim Win32_PhysicalMemoryArray | Where-Object { $_.Use -eq 3 } |
  Select-Object MemoryDevices }
$r.firmware = "$env:firmware_type"
""")

CPU = _script(r"""
Try-Read cpu { Cim Win32_Processor |
  Select-Object Name, Manufacturer, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed }
""")

MEMORY = _script(r"""
Try-Read modules { Cim Win32_PhysicalMemory | Select-Object Capacity, SMBIOSMemoryType,
  FormFactor, Speed, ConfiguredClockSpeed, Manufacturer, PartNumber, SerialNumber, DeviceLocator }
Try-Read computer { Cim Win32_ComputerSystem | Select-Object TotalPhysicalMemory }
""")

STORAGE = _script(r"""
Try-Read disks { Get-PhysicalDisk | Select-Object DeviceId, Model, FriendlyName, SerialNumber,
  AdapterSerialNumber, Size, @{n='Media';e={[int]$_.CimInstanceProperties['MediaType'].Value}},
  @{n='Bus';e={[int]$_.CimInstanceProperties['BusType'].Value}},
  @{n='Health';e={[int]$_.CimInstanceProperties['HealthStatus'].Value}} }
Try-Read drives { Cim Win32_DiskDrive | Select-Object Index, PNPDeviceID }
Try-Read predict { Cim MSStorageDriver_FailurePredictStatus 'root/wmi' |
  Select-Object InstanceName, PredictFailure }
Try-Read reliability { Get-PhysicalDisk | ForEach-Object {
  $id = $_.DeviceId
  $_ | Get-StorageReliabilityCounter | Select-Object @{n='DeviceId';e={$id}}, PowerOnHours } }
""")

BATTERY = _script(r"""
Try-Read static { Cim BatteryStaticData 'root/wmi' | Select-Object InstanceName,
  DesignedCapacity, ManufactureName, DeviceName, SerialNumber, Capabilities }
Try-Read full { Cim BatteryFullChargedCapacity 'root/wmi' |
  Select-Object InstanceName, FullChargedCapacity }
Try-Read cycles { Cim BatteryCycleCount 'root/wmi' | Select-Object InstanceName, CycleCount }
Try-Read win32 { Cim Win32_Battery | Select-Object Name, EstimatedChargeRemaining }
""")

DISPLAY = _script(r"""
Try-Read monitors { Cim WmiMonitorConnectionParams 'root/wmi' |
  Where-Object { $_.Active } | ForEach-Object {
    $id = $_.InstanceName -replace '_\d+$', ''
    $key = "HKLM:\SYSTEM\CurrentControlSet\Enum\$id\Device Parameters"
    $edid = (Get-ItemProperty -LiteralPath $key -Name EDID -ErrorAction SilentlyContinue).EDID
    [pscustomobject]@{
      Technology = [long]$_.VideoOutputTechnology
      Edid = $(if ($edid) { [Convert]::ToBase64String($edid) } else { '' })
    } } }
""")

# `netsh wlan show drivers` describes the adapter; it does not list networks.
NETWORK = _script(r"""
Try-Read adapters { Cim MSFT_NetAdapter 'root/StandardCimv2' |
  Where-Object { $_.HardwareInterface -and -not $_.Virtual } |
  Select-Object InterfaceDescription, NdisPhysicalMedium, PnPDeviceID }
Try-Read bluetooth { Cim Win32_PnPEntity | Where-Object { $_.PNPClass -eq 'Bluetooth' -and
  $_.PNPDeviceID -match '^(USB|PCI)\\' } | Select-Object Name, Manufacturer }
# It fails when the WLAN service is off, which must not lose the adapters above.
try { $r.wlan = "$(& "$env:SystemRoot\System32\netsh.exe" wlan show drivers)" }
catch { $r.wlan = '' }
""")

# InLocalMachineContainer tells built-in devices from plugged-in ones.
OTHER = _script(r"""
function Local-Devices($class) {
  Get-PnpDevice -Class $class -PresentOnly -ErrorAction SilentlyContinue | Where-Object {
    (Get-PnpDeviceProperty -InputObject $_ -KeyName 'DEVPKEY_Device_InLocalMachineContainer' `
      -ErrorAction SilentlyContinue).Data -eq $true
  } | Select-Object FriendlyName, Manufacturer, InstanceId
}
Try-Read video { Cim Win32_VideoController | Where-Object { $_.PNPDeviceID -match '^PCI\\' } |
  Select-Object Name, AdapterCompatibility }
Try-Read sound { Cim Win32_SoundDevice |
  Where-Object { $_.PNPDeviceID -match '^(HDAUDIO|INTELAUDIO|ACPI|SWC|SOUNDWIRE)\\' } |
  Select-Object Name, Manufacturer }
Try-Read cameras { Local-Devices 'Camera' }
Try-Read keyboards { Local-Devices 'Keyboard' }
Try-Read endpoints { Local-Devices 'AudioEndpoint' }
Try-Read touchpads { Get-PnpDevice -Class HIDClass -PresentOnly -ErrorAction SilentlyContinue |
  Where-Object { $_.HardwareID -contains 'HID_DEVICE_UP:000D_U:0005' } |
  Select-Object FriendlyName, Manufacturer, InstanceId }
Try-Read security { Cim Win32_PnPEntity | Where-Object { $_.PNPClass -eq 'SecurityDevices' } |
  Select-Object PNPDeviceID }
""")

ALL = {
    "system": SYSTEM,
    "cpu": CPU,
    "memory": MEMORY,
    "storage": STORAGE,
    "battery": BATTERY,
    "display": DISPLAY,
    "network": NETWORK,
    "other": OTHER,
}
