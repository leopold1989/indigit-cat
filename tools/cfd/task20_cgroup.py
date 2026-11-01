"""Read-only native limits under the manager's exact aggregate slice."""
import os
from pathlib import Path
from tools.cfd.contracts import ContractError, Record
from tools.cfd.linux_job import CgroupBinding, process_identity


class NativeGroup(CgroupBinding):
    def verify_scope(self) -> None:
        me=process_identity(os.getpid())
        expected=Path('/sys/fs/cgroup')/('cfdr2'+self.unit_name[6:-8]+'.slice')/self.unit_name/'supervisor'
        if (self.uid in (0,1000) or me.uid!=self.uid or me.boot_id!=self.boot_id
                or Path(me.cgroup_path)!=self.path or self.path!=expected or me.cgroup_inode!=self.inode
                or os.environ.get('INVOCATION_ID')!=self.unit_invocation_id):
            raise ContractError('OwnershipOrRecoveryUnknown','','Native manager/kernel identity changed')

    def configure_owned_limits(self) -> Record:
        """Task25/systemd configure limits; native never writes any controller."""
        return self.verify()

    def verify(self) -> Record:
        self.verify_scope()
        expected = {'cpu.max': f'{self.workers * 100000} 100000', 'memory.max': str(self.memory_bytes),
                    'memory.swap.max': '0', 'memory.oom.group': '1'}
        for group in (self.path.parent, self.path.parent.parent):
            if {k: (group / k).read_text().strip() for k in expected} != expected:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual native/aggregate scope limits changed')
        return {**expected, **{k: (self.path.parent / k).read_text() for k in
                               ('cpu.stat', 'memory.current', 'memory.peak', 'memory.events', 'cgroup.events', 'cgroup.procs')}}
