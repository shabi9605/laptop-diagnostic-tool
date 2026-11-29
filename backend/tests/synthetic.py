"""Hand-written inputs in each tool's documented format.

NOT captured from real laptops: they prove the parsing, not that a given model works.
"""

from __future__ import annotations

import base64


def make_edid(width=1920, height=1080, mm=(309, 174), vendor="LGD", product=0x1731, year=2021):
    data = bytearray(128)
    data[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    code = 0
    for letter in vendor:
        code = code << 5 | (ord(letter) - 64)
    data[8:10] = code.to_bytes(2, "big")
    data[10:12] = product.to_bytes(2, "little")
    data[17] = year - 1990
    data[21], data[22] = round(mm[0] / 10), round(mm[1] / 10)
    data[54:56] = (14000).to_bytes(2, "little")
    data[56], data[58] = width & 0xFF, (width >> 8) << 4
    data[59], data[61] = height & 0xFF, (height >> 8) << 4
    data[66], data[67] = mm[0] & 0xFF, mm[1] & 0xFF
    data[68] = (mm[0] >> 8) << 4 | mm[1] >> 8
    data[127] = -sum(data) % 256
    return bytes(data)


def windows_documents() -> dict:
    """A Dell laptop, run as administrator."""
    battery = r"ACPI\PNP0C0A\1_0"
    return {
        "system": {
            "errors": [],
            "firmware": "UEFI",
            "computer": [
                {"Manufacturer": "Dell Inc.", "Model": "Latitude 5420", "SystemSKUNumber": "0A20"}
            ],
            "product": [{"Version": "", "UUID": "0000-1", "IdentifyingNumber": "SN1"}],
            "bios": [{"SerialNumber": "SN1", "SMBIOSBIOSVersion": "1.33.0"}],
            "board": [{"Manufacturer": "Dell Inc.", "Product": "0M51J7", "SerialNumber": "/B/"}],
            "slots": [{"MemoryDevices": 2}],
        },
        "cpu": {
            "cpu": [
                {
                    "Name": "11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz",
                    "Manufacturer": "GenuineIntel",
                    "NumberOfCores": 4,
                    "NumberOfLogicalProcessors": 8,
                    "MaxClockSpeed": 2611,
                }
            ]
        },
        "memory": {
            # PowerShell 5.1 sometimes wraps arrays like this.
            "modules": {
                "value": [
                    {
                        "Capacity": 8 * 1024**3,
                        "SMBIOSMemoryType": 26,
                        "FormFactor": 12,
                        "Speed": 3200,
                        "ConfiguredClockSpeed": 2667,
                        "Manufacturer": "80AD000080AD",
                        "PartNumber": "HMA81 ",
                        "SerialNumber": f"M{i}",
                        "DeviceLocator": f"DIMM {i}",
                    }
                    for i in (1, 2)
                ],
                "Count": 2,
            },
            "computer": [{"TotalPhysicalMemory": 16_900_000_000}],
        },
        "storage": {
            "disks": [
                {
                    "DeviceId": "0",
                    "Model": "SAMSUNG MZVKW512HMJP-000H1",
                    "SerialNumber": "0025_3885_91B0_1234.",
                    "AdapterSerialNumber": "REAL1",
                    "Size": 512110190592,
                    "Media": 4,
                    "Bus": 17,
                    "Health": 0,
                },
                {"DeviceId": "1", "Model": "HDD", "Size": 10**12, "Media": 3, "Bus": 11},
                {"DeviceId": "2", "Model": "STICK", "Size": 10**10, "Media": 0, "Bus": 7},
                {"DeviceId": "3", "Model": "VHD", "Size": 10**10, "Media": 0, "Bus": 15},
            ],
            "drives": [
                {"Index": 0, "PNPDeviceID": r"SCSI\DISK&VEN_NVME\5&1"},
                {"Index": 1, "PNPDeviceID": r"SCSI\DISK&VEN_ATA\5&2"},
            ],
            "predict": [
                {"InstanceName": r"SCSI\Disk&Ven_NVMe\5&1_0", "PredictFailure": False},
                {"InstanceName": r"SCSI\Disk&Ven_ATA\5&2_0", "PredictFailure": True},
            ],
            "reliability": [
                {"DeviceId": "0", "PowerOnHours": 2953},
                {"DeviceId": "1", "PowerOnHours": 0},
            ],
        },
        "battery": {
            "static": [
                {
                    "InstanceName": battery,
                    "DesignedCapacity": 56000,
                    "ManufactureName": "SWD",
                    "DeviceName": "DELL 05R420C",
                    "SerialNumber": "77",
                    "Capabilities": 0x80000000,
                }
            ],
            "full": [{"InstanceName": battery, "FullChargedCapacity": 44800}],
            "cycles": [{"InstanceName": battery, "CycleCount": 0}],
            "win32": [{"Name": "DELL", "EstimatedChargeRemaining": 52}],
        },
        "display": {
            "monitors": [
                {"Technology": 2147483648, "Edid": base64.b64encode(make_edid()).decode()},
                {"Technology": 5, "Edid": ""},
            ]
        },
        "network": {
            "wlan": "Radio types supported : 802.11b 802.11g 802.11n 802.11a 802.11ac 802.11ax",
            "adapters": [
                {
                    "InterfaceDescription": "Intel(R) Wi-Fi 6 AX201 160MHz",
                    "NdisPhysicalMedium": 9,
                    "PnPDeviceID": "PCI\\A",
                },
                {
                    "InterfaceDescription": "Intel(R) Ethernet Connection I219-LM",
                    "NdisPhysicalMedium": 14,
                    "PnPDeviceID": "PCI\\B",
                },
                {
                    "InterfaceDescription": "Realtek USB GbE Family Controller",
                    "NdisPhysicalMedium": 14,
                    "PnPDeviceID": "USB\\C",
                },
                {
                    "InterfaceDescription": "Bluetooth Device (PAN)",
                    "NdisPhysicalMedium": 10,
                    "PnPDeviceID": "BTH\\D",
                },
            ],
            "bluetooth": [{"Name": "Intel(R) Wireless Bluetooth(R)", "Manufacturer": "Intel"}],
        },
        "other": {
            "video": [{"Name": "Intel(R) Iris(R) Xe Graphics"}],
            "sound": [{"Name": "Realtek(R) Audio"}, {"Name": "Intel(R) Display Audio"}],
            "cameras": [{"FriendlyName": "Integrated Webcam", "Manufacturer": "Microsoft"}],
            "keyboards": [
                {"FriendlyName": "PS/2 Keyboard", "Manufacturer": "(Standard keyboards)"}
            ],
            "touchpads": [{"FriendlyName": "HID-compliant touch pad", "Manufacturer": "(Std)"}],
            "endpoints": [{"InstanceId": "SWD\\MMDEVAPI\\{0.0.1.00000000}.{X}"}],
            "security": [{"PNPDeviceID": "ACPI\\MSFT0101\\1"}],
        },
    }


CPUINFO = "\n\n".join(
    f"processor\t: {i}\nvendor_id\t: GenuineIntel\n"
    "model name\t: 11th Gen Intel(R) Core(TM) i5-1145G7 @ 2.60GHz\n"
    f"physical id\t: 0\ncore id\t\t: {i % 4}"
    for i in range(8)
)

UDEV_MEMORY = """\
MEMORY_ARRAY_NUM_DEVICES=2
MEMORY_DEVICE_0_SIZE=8589934592
MEMORY_DEVICE_0_FORM_FACTOR=SODIMM
MEMORY_DEVICE_0_TYPE=DDR4
MEMORY_DEVICE_0_SPEED_MTS=3200
MEMORY_DEVICE_0_CONFIGURED_SPEED_MTS=2667
MEMORY_DEVICE_0_MANUFACTURER=SK Hynix
MEMORY_DEVICE_0_PART_NUMBER=HMA81
MEMORY_DEVICE_0_SERIAL_NUMBER=M1
MEMORY_DEVICE_0_LOCATOR=ChannelA
MEMORY_DEVICE_1_PRESENT=0
MEMORY_DEVICE_1_LOCATOR=ChannelB
"""

DMIDECODE = """\
Handle 0x0001, DMI type 16, 23 bytes
Physical Memory Array
\tNumber Of Devices: 2

Handle 0x0002, DMI type 17, 92 bytes
Memory Device
\tSize: 8 GB
\tForm Factor: Row Of Chips
\tLocator: ChannelA
\tType: LPDDR4
\tSpeed: 4267 MT/s
\tManufacturer: Samsung
\tSerial Number: 00000000
\tPart Number: K4U
\tConfigured Memory Speed: 4267 MT/s

Handle 0x0003, DMI type 17, 92 bytes
Memory Device
\tSize: No Module Installed
\tLocator: ChannelB
"""

INPUT_DEVICES = """\
I: Bus=0011 Vendor=0001 Product=0001 Version=ab83
N: Name="AT Translated Set 2 keyboard"

I: Bus=0003 Vendor=046d Product=c31c Version=0110
N: Name="Logitech USB Keyboard"

I: Bus=0018 Vendor=06cb Product=cd73 Version=0100
N: Name="SYNA8004:00 06CB:CD8B Touchpad"
"""
