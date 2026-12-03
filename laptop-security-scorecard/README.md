# Laptop Security Scorecard

Checks firewall, disk encryption, OS updates, open ports, admin accounts and
antivirus status, then gives a 0-100 score with fix steps.

## Checks (weighted out of 100)
| Check | Weight | Method |
|---|---|---|
| Firewall | 15 | `netsh advfirewall show allprofiles state` |
| Disk Encryption | 20 | `manage-bde -status` |
| OS Updates | 20 | `Get-HotFix` last install date |
| Open Ports | 15 | `psutil.net_connections` non-loopback listeners |
| Admin Accounts | 15 | `net localgroup administrators` |
| Antivirus/Defender | 15 | `Get-MpComputerStatus` |

## Usage
```bash
pip install -r requirements.txt
python security_scorecard.py
```
Run as Administrator for full BitLocker/service visibility — without it,
some checks fall back to partial-credit scoring rather than failing outright.
