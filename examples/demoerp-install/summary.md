# Installing DemoERP Server: short summary

**What:** a 90-second tutorial for IT administrators on installing the DemoERP server on Windows.
**Main idea:** check the prerequisites, run the installer in server mode on port 8124, open that port in the firewall, then confirm the service is running.
**Remember:** SQL Server 2019 must be installed *before* you start [00:26].

Key points
- Needs Windows Server 2022, 16 GB RAM and SQL Server 2019 [00:15]
- Installer: `setup.exe /mode=server /port=8124`, about 10 minutes [00:35]
- Open port 8124 in the firewall or clients can't connect [00:55]
- Check *Services > DemoERP Server > Running*; if stopped, start it and check the logs [01:15]

Limitations: the firewall command is cut off on screen [00:55]; the log location is not shown.
