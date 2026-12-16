import os, django, unittest
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
loader = unittest.TestLoader()
suite = unittest.TestSuite()
for mod in ["accounts.tests", "properties.tests", "bookings.tests", "payments.tests", "messaging.tests", "administration.tests"]:
    try:
        suite.addTests(loader.loadTestsFromName(mod))
        print("LOADED", mod)
    except Exception as e:
        print("SKIP ", mod, "->", type(e).__name__, str(e)[:100])
runner = unittest.TextTestRunner(verbosity=1, stream=open("qa_tests_result.txt", "w", encoding="utf-8"))
result = runner.run(suite)
with open("qa_tests_summary.txt", "w") as f:
    f.write(f"ran={result.testsRun} failures={len(result.failures)} errors={len(result.errors)}\n")
    for t, _ in result.failures + result.errors:
        f.write(str(t) + "\n")
print("DONE ran=%d failures=%d errors=%d" % (result.testsRun, len(result.failures), len(result.errors)))
