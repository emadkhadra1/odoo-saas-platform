exec(open('seed.py').read())
env.cr.commit()
exec(open('security.py').read())
