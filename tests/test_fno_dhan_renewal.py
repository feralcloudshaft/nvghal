"""Offline PowerShell/DPAPI tests; transport is replaced before every renewal."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'scripts'/'renew_fno_dhan_token.ps1'
POWERSHELL=shutil.which('powershell.exe')
PS_ENV=dict(os.environ, PSModulePath=str(Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/Modules'))


@unittest.skipUnless(os.name=='nt' and POWERSHELL,'Windows DPAPI/PowerShell required')
class DhanRenewalTests(unittest.TestCase):
    def run_case(self, body):
        with tempfile.TemporaryDirectory() as directory:
            test=Path(directory)/'offline.ps1'
            script_path=str(SCRIPT).replace("'","''")
            test.write_text("$ErrorActionPreference='Stop'\n. '"+script_path+"'\n"+r'''
function Assert-Case($Condition,[string]$Message) { if (-not $Condition) { throw $Message } }
function Fixture-Token([string]$Marker,[int]$Hours) {
    $Json=@{exp=[DateTimeOffset]::UtcNow.AddHours($Hours).ToUnixTimeSeconds();fixture=$Marker}|ConvertTo-Json -Compress
    $Payload=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Json)).TrimEnd('=').Replace('+','-').Replace('/','_')
    return "eyJhbGciOiJIUzI1NiJ9.$Payload.signature$Marker"
}
$CredentialPath=Join-Path $PSScriptRoot 'fixture.clixml'
$Old=Fixture-Token 'OLDSECRET' 2
$New=Fixture-Token 'NEWSECRET' 24
$Fixture=@{
    DHAN_CLIENT_ID=(ConvertTo-SecureString '100000001' -AsPlainText -Force)
    DHAN_ACCESS_TOKEN=(ConvertTo-SecureString $Old -AsPlainText -Force)
    TELEGRAM_BOT_TOKEN=(ConvertTo-SecureString 'UNRELATED_TELEGRAM_SECRET' -AsPlainText -Force)
    EXTRA_SECRET=(ConvertTo-SecureString 'EXTRA_SECRET_PRESERVED' -AsPlainText -Force)
}
$Fixture | Export-Clixml -LiteralPath $CredentialPath
$Before=(Get-FileHash -LiteralPath $CredentialPath).Hash
$script:Calls=0
function Invoke-FnoDhanRenewalRequest([string]$ClientId,[string]$AccessToken) {
    $script:Calls++
    Assert-Case ($ClientId -eq '100000001' -and $AccessToken -ceq $Old) 'Wrong mocked request credentials'
    return @{dhanClientId='100000001';accessToken=$New;expiryTime=([DateTimeOffset]::UtcNow.AddHours(24).ToOffset([TimeSpan]::FromMinutes(330)).DateTime.ToString('yyyy-MM-ddTHH:mm:ss'))}|ConvertTo-Json -Compress
}
'''+body+"\nWrite-Output 'OFFLINE CASE PASSED'\n",encoding='utf-8')
            result=subprocess.run([POWERSHELL,'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(test)],capture_output=True,text=True,timeout=45,env=PS_ENV)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('OFFLINE CASE PASSED',result.stdout)
            for secret in ('NEWSECRET','OLDSECRET','UNRELATED_TELEGRAM_SECRET','EXTRA_SECRET_PRESERVED','PRIVATE_RESPONSE_BODY'):
                self.assertNotIn(secret,result.stdout+result.stderr)

    def test_success_preserves_other_secrets_and_encrypts_replacement(self):
        self.run_case(r'''
$Result=Invoke-FnoDhanTokenRenewal $CredentialPath
Assert-Case ($Result.status -eq 'renewed_and_saved') 'Success receipt absent'
Assert-Case ($script:Calls -eq 1) 'Unexpected retry'
$Saved=Import-Clixml -LiteralPath $CredentialPath
Assert-Case ((Get-FnoRenewalPlainText $Saved.DHAN_ACCESS_TOKEN) -ceq $New) 'New token not saved'
Assert-Case ((Get-FnoRenewalPlainText $Saved.TELEGRAM_BOT_TOKEN) -ceq 'UNRELATED_TELEGRAM_SECRET') 'Other secret changed'
Assert-Case ((Get-FnoRenewalPlainText $Saved.EXTRA_SECRET) -ceq 'EXTRA_SECRET_PRESERVED') 'Extra secret changed'
Assert-Case (-not ([IO.File]::ReadAllText($CredentialPath)).Contains($New)) 'Token stored in plaintext'
Assert-Case (@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.renewal-candidate.*.clixml').Count -eq 0) 'Candidate left after commit'
''')

    def test_expired_token_never_calls_transport(self):
        self.run_case(r'''
$Fixture.DHAN_ACCESS_TOKEN=ConvertTo-SecureString (Fixture-Token 'EXPIRED' -1) -AsPlainText -Force
$Fixture|Export-Clixml -LiteralPath $CredentialPath
$Before=(Get-FileHash -LiteralPath $CredentialPath).Hash
try { Invoke-FnoDhanTokenRenewal $CredentialPath; throw 'Expected rejection' }
catch { Assert-Case ($_.Exception.Message -like 'Renewal did not start*') 'Wrong safe preflight error' }
Assert-Case ($script:Calls -eq 0) 'Expired token reached transport'
Assert-Case ((Get-FileHash -LiteralPath $CredentialPath).Hash -ceq $Before) 'Original file changed'
''')

    def test_wrong_identity_response_is_sanitized(self):
        self.run_case(r'''
function Invoke-FnoDhanRenewalRequest { $script:Calls++;return '{"dhanClientId":"999","accessToken":"PRIVATE_RESPONSE_BODY","expiryTime":"invalid"}' }
try { Invoke-FnoDhanTokenRenewal $CredentialPath; throw 'Expected rejection' }
catch { Assert-Case ($_.Exception.Message -like 'Renewal was attempted*') 'Wrong safe response error';Assert-Case (-not $_.Exception.Message.Contains('PRIVATE_RESPONSE_BODY')) 'Response leaked' }
Assert-Case ($script:Calls -eq 1) 'Unexpected retry'
Assert-Case ((Get-FileHash -LiteralPath $CredentialPath).Hash -ceq $Before) 'Original file changed'
''')

    def test_transport_uncertainty_does_not_retry_or_leak(self):
        self.run_case(r'''
function Invoke-FnoDhanRenewalRequest { $script:Calls++;throw 'PRIVATE_RESPONSE_BODY' }
try { Invoke-FnoDhanTokenRenewal $CredentialPath; throw 'Expected rejection' }
catch { Assert-Case ($_.Exception.Message -like 'Renewal was attempted*') 'Wrong safe transport error';Assert-Case (-not $_.Exception.Message.Contains('PRIVATE_RESPONSE_BODY')) 'Exception leaked' }
Assert-Case ($script:Calls -eq 1) 'Unexpected retry'
Assert-Case ((Get-FileHash -LiteralPath $CredentialPath).Hash -ceq $Before) 'Original file changed'
''')

    def test_expiry_disagreement_is_not_persisted(self):
        self.run_case(r'''
function Invoke-FnoDhanRenewalRequest {
    $script:Calls++
    return @{dhanClientId='100000001';accessToken=$New;expiryTime=([DateTimeOffset]::UtcNow.AddHours(2).ToString('o'))}|ConvertTo-Json -Compress
}
try { Invoke-FnoDhanTokenRenewal $CredentialPath; throw 'Expected rejection' }
catch { Assert-Case ($_.Exception.Message -like 'Renewal was attempted*') 'Wrong safe expiry error' }
Assert-Case ($script:Calls -eq 1) 'Unexpected retry'
Assert-Case ((Get-FileHash -LiteralPath $CredentialPath).Hash -ceq $Before) 'Invalid expiry persisted'
''')

    def test_concurrent_edit_preserved_and_candidate_kept_encrypted(self):
        self.run_case(r'''
function Invoke-FnoDhanRenewalRequest {
    $script:Calls++
    $Fixture.EXTRA_SECRET=ConvertTo-SecureString 'CONCURRENT_CHANGE' -AsPlainText -Force
    $Fixture|Export-Clixml -LiteralPath $CredentialPath
    return @{dhanClientId='100000001';accessToken=$New;expiryTime=([DateTimeOffset]::UtcNow.AddHours(24).ToString('o'))}|ConvertTo-Json -Compress
}
try { Invoke-FnoDhanTokenRenewal $CredentialPath; throw 'Expected rejection' }
catch { Assert-Case ($_.Exception.Message -like '*Encrypted recovery candidate:*') 'Recovery path missing' }
$Saved=Import-Clixml -LiteralPath $CredentialPath
Assert-Case ((Get-FnoRenewalPlainText $Saved.EXTRA_SECRET) -ceq 'CONCURRENT_CHANGE') 'Concurrent edit overwritten'
Assert-Case ((Get-FnoRenewalPlainText $Saved.DHAN_ACCESS_TOKEN) -ceq $Old) 'Original token overwritten'
$Candidates=@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.renewal-candidate.*.clixml')
Assert-Case ($Candidates.Count -eq 1) 'Encrypted candidate missing'
$Candidate=Import-Clixml -LiteralPath $Candidates[0].FullName
Assert-Case ((Get-FnoRenewalPlainText $Candidate.DHAN_ACCESS_TOKEN) -ceq $New) 'Candidate token missing'
Assert-Case (-not ([IO.File]::ReadAllText($Candidates[0].FullName)).Contains($New)) 'Candidate plaintext leak'
''')

    def test_direct_command_defaults_to_no_action(self):
        result=subprocess.run([POWERSHELL,'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(SCRIPT)],capture_output=True,text=True,timeout=20,env=PS_ENV)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('No renewal requested',result.stdout)


if __name__=='__main__':unittest.main()
