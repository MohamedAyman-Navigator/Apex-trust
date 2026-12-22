# Reference only. Every example is a comment. This file never changes firewall state.
# Proposed policy for a separately approved, isolated teaching workstation:
# Keep Windows Defender Firewall enabled. Deny unsolicited inbound traffic by
# default. Do not expose the prototype, SQLite, or a debugger on the network.
# Preserve essential management access. Review existing allow rules, profiles
# and centrally managed policy before any administrator makes a change.
#
# Get-NetFirewallProfile | Select-Object Name, Enabled, DefaultInboundAction
# Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True -DefaultInboundAction Block
# New-NetFirewallRule -DisplayName 'ApexTrust HTTPS lab' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -LocalAddress 127.0.0.1 -RemoteAddress 127.0.0.1 -Profile Any
#
# The app binds only to 127.0.0.1. Windows can exempt loopback from filtering.
# A default deny does not supersede other allow rules. Verify the effective policy.
# Rollback plan: remove only this named lab rule and restore the recorded profiles.
