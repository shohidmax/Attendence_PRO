const state = {
  selectedUserId: '',
  usersCache: [],
  autoSyncTimer: null,
};

const $ = (id) => document.getElementById(id);

function showToast(message, type = 'success') {
  const el = $('toast');
  el.textContent = message;
  el.className = `toast ${type}`;
  el.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { el.hidden = true; }, 4200);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setupAutoSync(seconds) {
  if (state.autoSyncTimer) {
    clearInterval(state.autoSyncTimer);
    state.autoSyncTimer = null;
  }
  if (seconds > 0) {
    state.autoSyncTimer = setInterval(() => {
      syncDevice(true);
    }, seconds * 1000);
  }
}

async function loadOverview() {
  const data = await api('/api/overview');
  const { stats, device_info: info, settings, today } = data;

  $('kpiUsers').textContent = stats.total_users;
  $('kpiLogs').textContent = stats.total_logs;
  $('kpiToday').textContent = `${stats.today_present} / ${stats.total_users}`;
  $('kpiTodayPresent').textContent = `${stats.today_logs} punch(es) today`;

  if (!$('dailyDate').value) {
    $('dailyDate').value = today;
  }

  $('cfgIp').value = settings.device_ip;
  $('cfgPort').value = settings.device_port;
  $('cfgKey').value = settings.comm_key;
  $('cfgAutoSync').value = String(settings.auto_sync_seconds || 0);
  setupAutoSync(settings.auto_sync_seconds || 0);

  if (info) {
    $('kpiDevice').textContent = info.device_name || 'ZKTeco F22';
    $('kpiSerial').textContent = `Serial: ${info.serial_number || '—'}`;
    $('kpiFingers').textContent = `${info.fingers_count ?? 0} fingerprint template(s)`;
    $('kpiLastSync').textContent = `Last sync: ${info.last_sync || '—'}`;

    $('metaName').textContent = info.device_name || '—';
    $('metaFirmware').textContent = info.firmware || '—';
    $('metaSerial').textContent = info.serial_number || '—';
    $('metaPlatform').textContent = info.platform || '—';
    $('metaTime').textContent = info.device_time || '—';
    $('metaCapacity').textContent = `${info.users_count ?? 0} users • ${info.fingers_count ?? 0} fingers • ${info.records_count ?? 0} logs`;
    $('metaLastSync').textContent = info.last_sync || '—';

    $('statusBadge').className = 'status-badge online';
    $('statusText').textContent = `Connected • ${settings.device_ip}:${settings.device_port}`;
  } else {
    $('statusBadge').className = 'status-badge offline';
    $('statusText').textContent = `Ready • ${settings.device_ip}:${settings.device_port}`;
  }
}

async function loadDailyReport() {
  const d = $('dailyDate').value || '';
  const data = await api(`/api/daily-report?report_date=${encodeURIComponent(d)}`);
  $('dailyDate').value = data.date;
  $('dailyPresentBadge').textContent = `Present: ${data.present}`;
  $('dailyAbsentBadge').textContent = `Absent: ${data.absent}`;

  const tbody = $('dailyBody');
  if (!data.rows.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="empty">No users found. Click <strong>Sync F22</strong> or <strong>+ Add User</strong>.</td></tr>';
    return;
  }

  tbody.innerHTML = data.rows.map((r) => {
    const statusClass = r.status === 'Present' ? 'pill-in' : 'pill-absent';
    const roleClass = r.role === 'Admin' ? 'pill-admin' : 'pill-user';
    return `
      <tr>
        <td><strong>${escapeHtml(r.user_id)}</strong></td>
        <td>${escapeHtml(r.name)}</td>
        <td><span class="pill ${roleClass}">${escapeHtml(r.role)}</span></td>
        <td><span class="pill ${statusClass}">${escapeHtml(r.status)}</span></td>
        <td><code>${escapeHtml(r.first_in)}</code></td>
        <td><code>${escapeHtml(r.last_out)}</code></td>
        <td>${escapeHtml(r.punches)}</td>
        <td>${escapeHtml(r.duration)}</td>
      </tr>
    `;
  }).join('');
}

async function loadAttendance() {
  const params = new URLSearchParams();
  if ($('attSearch').value.trim()) params.set('search', $('attSearch').value.trim());
  if ($('dateFrom').value) params.set('date_from', $('dateFrom').value);
  if ($('dateTo').value) params.set('date_to', $('dateTo').value);
  if (state.selectedUserId) params.set('user_id', state.selectedUserId);

  const data = await api(`/api/attendance?${params.toString()}`);
  const tbody = $('attendanceBody');
  if (!data.logs.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty">No attendance logs found. Click <strong>Sync F22</strong> to pull logs.</td></tr>';
    return;
  }

  tbody.innerHTML = data.logs.map((row, idx) => {
    const isOut = row.punch === 1 || row.punch === 2 || row.punch === 5;
    const pillClass = isOut ? 'pill-out' : 'pill-in';
    return `
      <tr>
        <td>${idx + 1}</td>
        <td><strong>${escapeHtml(row.user_id)}</strong></td>
        <td>${escapeHtml(row.user_name)}</td>
        <td><code>${escapeHtml(row.timestamp)}</code></td>
        <td><span class="pill ${pillClass}">${escapeHtml(row.punch_label)}</span></td>
        <td>${escapeHtml(row.status_label)}</td>
      </tr>
    `;
  }).join('');
}

async function loadUsers() {
  const q = $('userSearch').value.trim();
  const data = await api(`/api/users?search=${encodeURIComponent(q)}`);
  state.usersCache = data.users;
  const tbody = $('usersBody');
  if (!data.users.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty">No users synced yet. Click <strong>Sync F22</strong> or <strong>+ Add New User</strong>.</td></tr>';
    return;
  }

  tbody.innerHTML = data.users.map((u) => {
    const roleClass = u.role === 'Admin' ? 'pill-admin' : 'pill-user';
    const uidSafe = escapeHtml(u.user_id);
    return `
      <tr>
        <td>${escapeHtml(u.uid)}</td>
        <td><strong>${uidSafe}</strong></td>
        <td>${escapeHtml(u.name || '—')}</td>
        <td><span class="pill ${roleClass}">${escapeHtml(u.role)}</span></td>
        <td>${escapeHtml(u.card && u.card !== '0' ? u.card : '—')}</td>
        <td>${escapeHtml(u.total_logs)}</td>
        <td>
          <div class="row-actions">
            <button class="btn btn-secondary btn-sm" onclick="openEditUser('${uidSafe}')">Edit</button>
            <button class="btn btn-primary btn-sm" onclick="enrollFinger('${uidSafe}')">Enroll Finger</button>
            <button class="btn btn-ghost btn-sm" onclick="filterByUser('${uidSafe}')">Logs</button>
            <button class="btn btn-danger btn-sm" onclick="deleteUser('${uidSafe}')">Delete</button>
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

function switchTab(tabName) {
  document.querySelectorAll('.tab').forEach((t) => {
    t.classList.toggle('active', t.dataset.tab === tabName);
  });
  document.querySelectorAll('.panel').forEach((p) => {
    p.classList.toggle('active', p.id === `tab-${tabName}`);
  });
}

window.filterByUser = function (userId) {
  state.selectedUserId = userId;
  $('attSearch').value = userId;
  switchTab('attendance');
  loadAttendance();
};

function openAddUserModal() {
  $('userModalTitle').textContent = 'Add New User to F22';
  $('uUid').value = '';
  $('uUserId').value = '';
  $('uUserId').disabled = false;
  $('uName').value = '';
  $('uRole').value = 'User';
  $('uPassword').value = '';
  $('uCard').value = '0';
  $('userModal').hidden = false;
  $('uUserId').focus();
}

window.openEditUser = function (userId) {
  const u = state.usersCache.find((x) => String(x.user_id) === String(userId));
  if (!u) return;
  $('userModalTitle').textContent = `Edit User #${u.user_id}`;
  $('uUid').value = u.uid || '';
  $('uUserId').value = u.user_id;
  $('uUserId').disabled = true;
  $('uName').value = u.name || '';
  $('uRole').value = u.role || 'User';
  $('uPassword').value = '';
  $('uCard').value = u.card && u.card !== '' ? u.card : '0';
  $('userModal').hidden = false;
  $('uName').focus();
};

function closeUserModal() {
  $('userModal').hidden = true;
}

window.enrollFinger = async function (userId) {
  if (!confirm(`Start fingerprint enrollment on ZKTeco F22 for User #${userId}?\n\nAfter clicking OK, place the user's finger on the F22 scanner 3 times.`)) {
    return;
  }
  showToast(`Waiting for finger scan on F22 for User #${userId}...`);
  try {
    await api(`/api/users/${encodeURIComponent(userId)}/enroll`, {
      method: 'POST',
      body: JSON.stringify({ temp_id: 0 }),
    });
    showToast(`Fingerprint enrolled for User #${userId}!`);
    await syncDevice(true);
  } catch (err) {
    showToast(err.message, 'error');
  }
};

window.deleteUser = async function (userId) {
  if (!confirm(`Delete User #${userId} from the ZKTeco F22 device and dashboard?`)) {
    return;
  }
  try {
    await api(`/api/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
    showToast(`User #${userId} deleted from F22.`);
    await Promise.all([loadOverview(), loadUsers(), loadDailyReport()]);
  } catch (err) {
    showToast(err.message, 'error');
  }
};

async function syncDevice(silent = false) {
  const btn = $('btnSync');
  const spinner = btn.querySelector('.btn-spinner');
  btn.disabled = true;
  spinner.hidden = false;
  try {
    const res = await api('/api/sync', { method: 'POST' });
    if (!silent) {
      showToast(`Synced ${res.synced_users} users & ${res.fetched_logs} logs (${res.new_logs} new)`);
    }
    await Promise.all([loadOverview(), loadDailyReport(), loadAttendance(), loadUsers()]);
  } catch (err) {
    $('statusBadge').className = 'status-badge offline';
    $('statusText').textContent = 'Device unreachable';
    if (!silent) showToast(err.message, 'error');
  } finally {
    btn.disabled = false;
    spinner.hidden = true;
  }
}

// Event Listeners
document.querySelectorAll('.tab').forEach((btn) => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

$('btnSync').addEventListener('click', () => syncDevice(false));
$('btnAddUserTop').addEventListener('click', openAddUserModal);
$('btnAddUserTab').addEventListener('click', openAddUserModal);
$('btnCloseModal').addEventListener('click', closeUserModal);
$('btnCancelModal').addEventListener('click', closeUserModal);

$('userModal').addEventListener('click', (e) => {
  if (e.target === $('userModal')) closeUserModal();
});

$('userForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = $('btnSaveUser');
  btn.disabled = true;
  try {
    const payload = {
      user_id: $('uUserId').value.trim(),
      name: $('uName').value.trim(),
      role: $('uRole').value,
      password: $('uPassword').value.trim(),
      card: Number($('uCard').value || 0),
      uid: $('uUid').value ? Number($('uUid').value) : null,
    };
    await api('/api/users', { method: 'POST', body: JSON.stringify(payload) });
    closeUserModal();
    showToast(`User #${payload.user_id} (${payload.name}) saved on ZKTeco F22!`);
    await Promise.all([loadOverview(), loadUsers(), loadDailyReport()]);
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
});

$('btnExport').addEventListener('click', () => {
  const params = new URLSearchParams();
  if ($('attSearch').value.trim()) params.set('search', $('attSearch').value.trim());
  if ($('dateFrom').value) params.set('date_from', $('dateFrom').value);
  if ($('dateTo').value) params.set('date_to', $('dateTo').value);
  if (state.selectedUserId) params.set('user_id', state.selectedUserId);
  window.location.href = `/api/export/csv?${params.toString()}`;
});

$('btnLoadDaily').addEventListener('click', loadDailyReport);
$('dailyDate').addEventListener('change', loadDailyReport);

$('btnFilter').addEventListener('click', () => {
  state.selectedUserId = '';
  loadAttendance();
});

$('attSearch').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    state.selectedUserId = '';
    loadAttendance();
  }
});

$('btnClearFilter').addEventListener('click', () => {
  state.selectedUserId = '';
  $('attSearch').value = '';
  $('dateFrom').value = '';
  $('dateTo').value = '';
  loadAttendance();
});

$('btnUserSearch').addEventListener('click', loadUsers);
$('userSearch').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') loadUsers();
});

$('settingsForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api('/api/settings', {
      method: 'POST',
      body: JSON.stringify({
        device_ip: $('cfgIp').value.trim(),
        device_port: Number($('cfgPort').value),
        comm_key: Number($('cfgKey').value),
        auto_sync_seconds: Number($('cfgAutoSync').value),
      }),
    });
    showToast('Settings saved!');
    await loadOverview();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnTestConn').addEventListener('click', async () => {
  try {
    const res = await api('/api/test-connection', {
      method: 'POST',
      body: JSON.stringify({
        device_ip: $('cfgIp').value.trim(),
        device_port: Number($('cfgPort').value),
        comm_key: Number($('cfgKey').value),
        auto_sync_seconds: Number($('cfgAutoSync').value),
      }),
    });
    showToast(`Connected to ${res.device_info.device_name} (${res.device_info.serial_number})`);
    await loadOverview();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnSyncTime').addEventListener('click', async () => {
  try {
    const res = await api('/api/sync-time', { method: 'POST' });
    showToast(`F22 clock synced to ${res.device_time}`);
    await loadOverview();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnTestVoice').addEventListener('click', async () => {
  try {
    await api('/api/device/test-voice', { method: 'POST', body: JSON.stringify({ index: 0 }) });
    showToast('Voice / Beep command sent to F22!');
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnUnlockDoor').addEventListener('click', async () => {
  try {
    await api('/api/device/unlock', { method: 'POST', body: JSON.stringify({ seconds: 3 }) });
    showToast('Door relay unlocked for 3 seconds!');
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnBackupNow').addEventListener('click', async () => {
  try {
    const res = await api('/api/device/backup', { method: 'POST' });
    showToast(`Backup saved (${res.backup.users_count} users, ${res.backup.logs_count} logs) in backups/`);
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnRestartDevice').addEventListener('click', async () => {
  if (!confirm('Restart the ZKTeco F22 device now?')) return;
  try {
    await api('/api/device/restart', { method: 'POST' });
    showToast('Restart command sent to F22.');
  } catch (err) {
    showToast(err.message, 'error');
  }
});

$('btnClearDeviceLogs').addEventListener('click', async () => {
  if (!confirm('Clear ALL attendance logs from the F22 device memory?\n\nA full backup will be saved automatically in backups/ first.')) {
    return;
  }
  if (!confirm('Are you 100% sure you want to clear attendance logs on the F22 device?')) {
    return;
  }
  try {
    const res = await api('/api/device/clear-attendance', { method: 'POST' });
    showToast(`Backup saved (${res.backup.attendance_csv}) and F22 logs cleared.`);
    await loadOverview();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

(async function init() {
  try {
    await loadOverview();
    await Promise.all([loadDailyReport(), loadAttendance(), loadUsers()]);
  } catch (err) {
    showToast(err.message, 'error');
  }
})();
