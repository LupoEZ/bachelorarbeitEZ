import setuptools

with open("README.md", "r") as fh:
	long_description = fh.read()

setup_args = dict(
	name="swsEnergyMetering",
	version="0.1",
	author="mweber",
	author_email="",
	description="energy measurement tooling",
	long_description=long_description,
	long_description_content_type="text/markdown",
	url="https://github.com/smba/pycosa",
	packages=setuptools.find_packages(),
	classifiers=[
        	"Programming Language :: Python :: 3",
        	"License :: OSI Approved :: MIT License",
        	"Operating System :: OS Independent",
    	],
	python_requires='>=3.6',
)

install_requires = [
	"hydra-core==1.0.6",
	"joblib==1.0.1",
	"omegaconf==2.0.6",
	"paho-mqtt==1.5.1",
	"pandas==1.2.2",
	"requests==2.25.1",
	"psutil==5.8.0"
]

if __name__ == "__main__":
	setuptools.setup(**setup_args, install_requires=install_requires)
