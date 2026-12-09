-- Rig Personnel (MySQL): new page Email Notification Letter (a letter to an employee on a rig, printed as PDF and mailed; View, Add, Edit, Delete, Export). No one has the right until it is granted under User Rights.
-- Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO serosIT.sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.email_notification_letter', 'Email Notification Letter', 'Rig Personnel', 87, 20, 1,1,1,1, 1,0, 1, NOW(), NOW() FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM serosIT.sys_menu WHERE menu_key = 'hr.email_notification_letter');
