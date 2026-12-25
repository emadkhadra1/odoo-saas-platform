import secrets
folder=Path(os.environ['PGHOST'])/'roles'
folder.mkdir(mode=0o700,exist_ok=True)
for role,groups in {
'PM':['project.group_project_manager','hr_timesheet.group_timesheet_manager'],
'BUYER':['purchase.group_purchase_user'],
'STORE':['stock.group_stock_user'],
'ENG':['project.group_project_user','hr_timesheet.group_hr_timesheet_user'],
'TECH':['project.group_project_user','hr_timesheet.group_hr_timesheet_user'],
'SUP':['project.group_project_user','hr_timesheet.group_hr_timesheet_user'],
'ACC':['account.group_account_user'],
'HR':['hr.group_hr_user'],
}.items():
    if get('user_'+role):continue
    path=folder/role
    if not path.exists():path.write_text(secrets.token_urlsafe(24))
    emp=get(role)
    u=new('user_'+role,'res.users',login='demo.'+role.lower(),name=emp.name if emp else 'Demo HR',password=path.read_text(),groups_id=[Command.set([ref(g).id for g in ['base.group_user']+groups])])
    if emp:emp.user_id=u
