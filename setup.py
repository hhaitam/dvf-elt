from setuptools import find_packages, setup

setup(
    name="dvf-elt",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    install_requires=[
        "requests",
        "psycopg[binary]",
    ],
    extras_require={
        "dev": [
            "pytest",
            "ruff==0.17.8",
        ],
        "dbt": [
            "dbt-core>=1.12,<2",
            "dbt-postgres>=1.11,<2",
        ],
        "export": [
            "pandas",
            "pyarrow",
        ],
    },
)

