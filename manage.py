
# import os
# import sys


# def main():
#     # os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
#     os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
#     from django.core.management import execute_from_command_line
#     execute_from_command_line(sys.argv)


# if __name__ == "__main__":
#     main()

# #!/usr/bin/env python
import os
import sys
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django."
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()