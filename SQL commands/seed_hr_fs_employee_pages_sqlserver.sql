-- Rig Personnel (SQL Server): FS Employee and FS Employee Status become pages of their own under Rig Personnel (they were under Masters), and the joiner page is
-- renamed Make Employee. Existing rights on the two Masters pages are copied to the new pages so nobody loses access. Safe to run more than once.
-- Run after `python manage.py migrate`.
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.fs_employee', N'FS Employee', N'Rig Personnel', 87, 7, 1,0,1,0, 1,0, 1, GETDATE(), GETDATE() 
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'hr.fs_employee');
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.fs_emp_status', N'FS Employee Status', N'Rig Personnel', 87, 8, 1,1,1,1, 1,0, 1, GETDATE(), GETDATE() 
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'hr.fs_emp_status');
UPDATE sys_menu SET menu_label = N'Make Employee', edit_available = 0, mod_dt = GETDATE() WHERE menu_key = 'hr.fs_employees';

INSERT INTO sys_user_permissions (user_id, menu_key, can_view, can_add, can_edit, can_delete, can_export, granted_by, granted_at, updated_at)
SELECT p.user_id, 'hr.fs_employee', p.can_view, 0, p.can_edit, 0, p.can_export, p.granted_by, GETDATE(), GETDATE()
FROM sys_user_permissions p
WHERE p.menu_key = 'masters.fs_employees'
  AND NOT EXISTS (SELECT 1 FROM sys_user_permissions x WHERE x.user_id = p.user_id AND x.menu_key = 'hr.fs_employee');
INSERT INTO sys_user_permissions (user_id, menu_key, can_view, can_add, can_edit, can_delete, can_export, granted_by, granted_at, updated_at)
SELECT p.user_id, 'hr.fs_emp_status', p.can_view, p.can_add, p.can_edit, p.can_delete, p.can_export, p.granted_by, GETDATE(), GETDATE()
FROM sys_user_permissions p
WHERE p.menu_key = 'masters.fs_emp_cur_status'
  AND NOT EXISTS (SELECT 1 FROM sys_user_permissions x WHERE x.user_id = p.user_id AND x.menu_key = 'hr.fs_emp_status');
