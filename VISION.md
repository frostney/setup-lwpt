# One verified LWPT tool for each job

An ecosystem project chooses an exact LWPT release independently of the
libraries in its manifest. Given that release and a supported runner, setup
puts the matching executable on PATH for later workflow steps. On Windows
it can connect an existing Free Pascal installation to the chosen target.

Keep the project in control of compiler installation, dependency resolution,
caches and which checks run. A setup step must work before checkout. It must
fail clearly if it cannot verify or run the chosen executable.
