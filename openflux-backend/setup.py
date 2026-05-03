"""Setup script for Strategy Miner package."""

from setuptools import find_packages, setup

setup(
    name="strategy_miner",
    version="0.1.0",
    description="OpenFlux - Chat-based Crypto Strategy Mining System",
    author="Your Name",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        # Core dependencies
        "pandas>=2.0.0",

        # Scraper dependencies
        "requests>=2.31.0",
        "beautifulsoup4>=4.12.0",
        "lxml>=5.0.0",
        "tqdm>=4.66.0",
        "tenacity>=8.2.0",

        # Configuration
        "pyyaml>=6.0.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "black>=23.0.0",
            "ruff>=0.1.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "strategy-miner=strategy_miner.cli:main",
        ],
    },
)
