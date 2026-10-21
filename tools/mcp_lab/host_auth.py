import win32api
import win32con
import win32security

from .contracts import decode
from .errors import LabError
from .service_identity import validate_descriptor
from .transport import PERMISSIONS


def acl_scope(path):
    token_handle = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user = win32security.ConvertSidToStringSid(win32security.GetTokenInformation(token_handle, win32security.TokenUser)[0])
    finally:
        token_handle.Close()
    allowed = {user, 'S-1-5-18'}
    for target in (path, path.parent):
        security = win32security.GetNamedSecurityInfo(str(target), win32security.SE_FILE_OBJECT,
                                                    win32security.DACL_SECURITY_INFORMATION)
        acl = security.GetSecurityDescriptorDacl()
        if acl is None or not 2 <= acl.GetAceCount() <= 4:
            raise LabError('auth_forbidden', 'host credential ACL has unregistered entries')
        if target == path.parent and not security.GetSecurityDescriptorControl()[0] & win32security.SE_DACL_PROTECTED:
            raise LabError('auth_forbidden', 'host credential parent ACL is not protected')
        principals, applicable = set(), set()
        for index in range(acl.GetAceCount()):
            ace = acl.GetAce(index)
            if (ace[0][0] != win32security.ACCESS_ALLOWED_ACE_TYPE or
                    ace[0][1] not in {0, 11, 16} or ace[1] not in {2032127, win32con.GENERIC_ALL}):
                raise LabError('auth_forbidden', 'host credential ACL type, inheritance, or rights unregistered')
            sid = win32security.ConvertSidToStringSid(ace[-1])
            principals.add(sid)
            if not ace[0][1] & win32con.INHERIT_ONLY_ACE:
                applicable.add(sid)
        if principals != allowed or applicable != allowed:
            raise LabError('auth_forbidden', 'host credential ACL contains other or inapplicable principals')


def credential(descriptor):
    from pathlib import Path
    validate_descriptor(descriptor)
    for name in descriptor['credentialFiles']:
        path = Path(name)
        if path.stat().st_size > 16384:
            raise LabError('resource_exhausted', 'host credential file too large')
        data = decode(path.read_bytes())
        if data['role'] != 'operator':
            continue
        if data['campaignId'] != descriptor['campaignId'] or data['permissions'] != PERMISSIONS['operator']:
            raise LabError('auth_forbidden', 'host credential scope differs')
        acl_scope(path)
        return data['token'], {'file': str(path), 'allowedPrincipals': 'current-user-and-SYSTEM',
            'fileAndParentAclChecked': True, 'tokenLiteralRetained': False}
    raise LabError('auth_forbidden', 'host has no registered operator credential')
