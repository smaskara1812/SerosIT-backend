-- Masters > HR (SQL Server): new page Rig Crew Groups. Delete is not available, as in legacy. Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'masters.crew_groups', N'Rig Crew Groups', N'Masters · HR', 20, 14, 1,1,1,0, 1,0, 1, GETDATE(), GETDATE()
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'masters.crew_groups');
