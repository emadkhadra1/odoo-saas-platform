exec(open('seed.py').read())
exec(open('verify.py').read())
env.cr.commit()
