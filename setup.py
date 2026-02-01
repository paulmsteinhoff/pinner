from setuptools import setup, find_packages

setup(
    name="pinner",
    version="0.1.0",
    description="Bluetooth Pin Gun Monitor Application",
    author="Your Name",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "bleak>=0.21.0",
        "pydantic>=2.0.0",
        "rich>=13.0.0",
        "click>=8.0.0",
        "python-dotenv>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "pinner=main:cli",
        ],
    },
)
