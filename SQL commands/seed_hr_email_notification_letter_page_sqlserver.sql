-- Rig Personnel (SQL Server): new page Email Notification Letter (View, Add, Edit, Delete, Export). No one has the right until it is granted under User Rights.
-- Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.email_notification_letter', N'Email Notification Letter', N'Rig Personnel', 87, 20, 1,1,1,1, 1,0, 1, GETDATE(), GETDATE()
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'hr.email_notification_letter');
