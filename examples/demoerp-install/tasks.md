# Procedure: install the DemoERP server on Windows
Source: Installing DemoERP Server (tutorial.mp4) · Video time: 01:30 · Estimated time: about 10 minutes for the installer [00:36]

## Before you start
- [ ] Windows Server 2022 [00:15]
- [ ] At least 16 GB of RAM [00:16]
- [ ] SQL Server 2019 **already installed** [00:26]

## Steps
### 1. Run the installer in server mode  [00:35]
- Do: run the installer from a command prompt
- Command (copied from the video, check before running): `setup.exe /mode=server /port=8124`
- Expected result: installation finishes after about 10 minutes [00:36]

### 2. Open port 8124 in the Windows firewall  [00:55]
- Command (copied from the video, **incomplete on screen**): `netsh advfirewall ... localport=8124`
- Why: otherwise clients cannot connect [00:56]

### 3. Check the service  [01:15]
- Where: Services > DemoERP Server
- Expected result: status **Running**

## If something goes wrong
- Service stopped: start it and check the logs [01:16]

## Not covered by the video
- The full firewall command (cut off on screen)
- Where the logs are stored
