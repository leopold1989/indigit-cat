import unittest

import win32security

from support import workspace
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.host_auth import acl_scope
from tools.mcp_lab.store_types import uid
from tools.mcp_lab.transport import issue_token


class HostAuthAclTests(unittest.TestCase):
    def test_real_split_inheritance_acl_accepts_only_user_and_system(self):
        path, _ = issue_token(workspace(self) / 'credentials', uid(), 'operator')
        try:
            acl_scope(path)
            security = win32security.GetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
                                                        win32security.DACL_SECURITY_INFORMATION)
            acl = security.GetSecurityDescriptorDacl()
            acl.AddAccessAllowedAce(win32security.ACL_REVISION, 2032127,
                                   win32security.CreateWellKnownSid(win32security.WinWorldSid))
            win32security.SetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT,
                win32security.DACL_SECURITY_INFORMATION, None, None, acl, None)
            with self.assertRaises(LabError):
                acl_scope(path)
        finally:
            path.unlink()
            path.parent.rmdir()
