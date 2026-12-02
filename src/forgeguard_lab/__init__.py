"""ForgeGuard replay lab. The only package allowed to write setpoints, and only inside the lab.

Safety rules (forgeguard-lab-safety skill):
* run only in the Docker network ``fg_lab`` (internal, no published ports) or on 127.0.0.1;
* ``netguard.require_lab_target`` refuses any public address before a client connects;
* never point the injector at equipment you do not own.
"""
