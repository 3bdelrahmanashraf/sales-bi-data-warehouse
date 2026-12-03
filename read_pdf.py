import subprocess
result = subprocess.run(['powershell', '-Command', 'Get-Content "C:\\Users\\3bdelrahman\\Documents\\Proposal.datawarehouse.pdf" -Encoding UTF8'], capture_output=True, text=True)
print(result.stdout[:10000])