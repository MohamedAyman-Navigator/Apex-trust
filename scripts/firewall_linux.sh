#!/bin/sh
# Reference only. All examples are comments. This file never changes firewall state.
# Proposed inbound policy for a dedicated, isolated UFW lab host:
# Review existing allows, IPv6 and management access before any approved change.
# sudo ufw status verbose
# sudo ufw default deny incoming
# sudo ufw allow in on lo proto tcp from 127.0.0.1 to 127.0.0.1 port 8443
# sudo ufw status numbered
# No network-facing exception for HTTP 5000, databases or a debug service.
# UFW normally permits loopback ahead of user rules. Keep the loopback bind.
# Review effective rules. Remove only the approved lab rule and restore the
# previous policy during rollback. No activation or reset is included.
