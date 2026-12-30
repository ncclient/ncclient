# ncclient: Python library for NETCONF clients

![Build Status](https://github.com/ncclient/ncclient/actions/workflows/check.yaml/badge.svg)
[![Coverage Status](https://coveralls.io/repos/github/ncclient/ncclient/badge.svg?branch=master)](https://coveralls.io/github/ncclient/ncclient?branch=master)
[![Documentation Status](https://readthedocs.org/projects/ncclient/badge/?version=latest)](https://readthedocs.org/projects/ncclient/?badge=latest)

> [!NOTE]
> **`v0.9.0rc1` is out for testing.** It's the release candidate for 0.9.0, the release that prepares for 1.0. Install it with `pip install ncclient==0.9.0rc1` (`--pre` would also install pre-releases of lxml and paramiko), read the [release notes](https://github.com/ncclient/ncclient/releases/tag/v0.9.0rc1), and please report problems as issues. The plan for 1.0 is in [PREPARE_FOR_1_0_0.md](https://github.com/ncclient/ncclient/blob/master/PREPARE_FOR_1_0_0.md).

ncclient is a Python library that facilitates client-side scripting
and application development around the NETCONF protocol. `ncclient` was
developed by [Shikar Bhushan](http://schmizz.net). It is now maintained
by [Leonidas Poulopoulos (@leopoul)](http://ncclient.org) and Einar Nilsen-Nygaard (@einarnn)

**Docs**: [http://ncclient.readthedocs.org](http://ncclient.readthedocs.org)

**PyPI**: [https://pypi.python.org/pypi/ncclient](https://pypi.python.org/pypi/ncclient)

## Recent Highlights

> [!NOTE]
> This table is no longer updated and ends at `0.7.1`. For later releases and all release notes, see the [list of releases on GitHub](https://github.com/ncclient/ncclient/releases).

| Date | Release | Description |
| :----: | :-----: | :---------- |
| 03/15/26 | `0.7.1` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.7.1) |
| 08/25/25 | `0.7.0` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.7.0) |
| 03/02/25 | `0.6.19` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.19) |
| 03/01/25 | `0.6.18` | Pulled due to incorrect packaging |
| 02/22/25 | `0.6.17` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.17) |
| 10/09/24 | `0.6.16` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.16) |
| 10/18/23 | `0.6.15` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.15) |
| 10/17/23 | `0.6.14` | Pulled; superseded by `0.6.15` |
| 04/10/22 | `0.6.13` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.13) |
| 05/29/21 | `0.6.12` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.12) |
| 05/27/21 | `0.6.11` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.11) |
| 02/18/21 | `0.6.10` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.10) |
| 08/08/20 | `0.6.9` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.9) |
| 08/01/20 | `0.6.8` | Pulled due to accidental breaking API change |
| 12/21/19 | `0.6.7` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.7) |
| 05/27/19 | `0.6.6` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.6) |
| 05/27/19 | `0.6.5` | Pulled due to bug in PyPi upload |
| 04/07/19 | `0.6.4` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.4) |
| 09/26/18 | `0.6.3` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.3) |
| 08/20/18 | `0.6.2` | See [release page](https://github.com/ncclient/ncclient/releases/tag/v0.6.2) |
| 07/02/18 | `0.6.0` | Minor release reinstating Python 3.7 and greater compatibility, but necessitating a change to client code that uses `async_mode`. |
| 07/02/18 | `0.5.4` | New release rolling up myriad of small commits since `0.5.3`. Please note that this release is **incompatible wth Python 3.7** due to the use of a new Python 3.7 keyword, `async`, in function signatures. This will be resolved in 0.6.0 |

## Requirements

* Python 3.11+
* paramiko 3.2+
* lxml 4.9.3+
* Optional: ssh-python 1.1.1+, for the provisional libssh transport (`pip install ncclient[libssh]`)

**paramiko 5 and old devices:** paramiko 5.0 removed the SHA-1 `ssh-rsa` signature algorithm entirely. RSA key
authentication to devices that only accept `ssh-rsa` fails with `Unable to agree on a pubkey algorithm`, and no
ncclient option can restore it (`disabled_algorithms` can only disable algorithms). Use `pip install "paramiko<5"`
for such devices, or switch them to an Ed25519 or ECDSA key or to RSA with SHA-2.

lxml's wheels include libxml2 and libxslt, so pip needs nothing else on Linux, Windows or macOS. Only if pip has
to build lxml from source, because there's no wheel for your platform, do you need a C compiler and their
development packages (on Debian/Ubuntu, `libxml2-dev` and `libxslt1-dev`).

## Installation

Install via pip:

    pip install ncclient

    # to install dependencies to use ssh-python instead of Paramiko
    pip install ncclient[libssh]

Also locally via pip from within local clone:

    pip install -U .

## Examples

    [ncclient] $ python examples/base/*.py

As of `0.7.0` it is possible to use `ssh-python` instead of `Paramiko`. For a
simple example of how to use `ssh-python` see [nc11.py](examples/base/nc11.py)

## Usage

### Get device running config

Use either an interactive Python console (ipython) or integrate the following in your code:

    from ncclient import manager

    with manager.connect(host=host, port=830, username=user, hostkey_verify=False) as m:
        c = m.get_config(source='running').data_xml
        with open("%s.xml" % host, 'w') as f:
            f.write(c)

As of 0.4.1 ncclient integrates Juniper's and Cisco's forks, lots of new concepts
have been introduced that ease management of Juniper and Cisco devices respectively.
The biggest change is the introduction of device handlers in connection paramms.
For example to invoke Juniper's functions annd params one has to re-write the above with `device_params={'name':'junos'}`:

    from ncclient import manager

    with manager.connect(host=host, port=830,
                         username=user, hostkey_verify=False,
                         device_params={'name':'junos'}) as m:
        c = m.get_config(source='running').data_xml
        with open("%s.xml" % host, 'w') as f:
            f.write(c)

Device handlers are easy to implement and prove to be futureproof.

### Supported device handlers

When instantiating a connection to a known type of NETCONF server:

* Alcatel Lucent: `device_params={'name':'alu'}`
* Ciena: `device_params={'name':'ciena'}`
* Cisco:
  * CSR: `device_params={'name':'csr'}` (deprecated, removed in 1.0: use `iosxe`)
  * Nexus: `device_params={'name':'nexus'}`
  * IOS XR: `device_params={'name':'iosxr'}`
  * IOS XE: `device_params={'name':'iosxe'}`
* H3C: `device_params={'name':'h3c'}`
* HP Comware: `device_params={'name':'hpcomware'}`
* Huawei:
  * `device_params={'name':'huawei'}`
  * `device_params={'name':'huaweiyang'}`
* Juniper: `device_params={'name':'junos'}`
* Server or anything not in above: `device_params={'name':'default'}`

## For Developers

### Running Unit Tests Locally

To run the same tests locally as are run via GitHub's CI/CD integration with Travis, the following istructions can be followed:

1. Create a virtual environment, in this case using `virtualenvwrapper`:

       mkvirtualenv ncclient-testing

2. Install your local `ncclient` package (ensuring you are in your virtual environment):

       pip install -U .

3. Install testing dependencies:

       pip install pytest coverage coveralls mock

4. Finally, run the tests:

       pytest test --verbosity=3

    For coverage, showing missing lines do:

       coverage run -m pytest test --verbosity=3 && coverage report -m

### Making a Release

Releases are built with `hatchling` and versioned from Git tags using `hatch-vcs`.
Tags must use the `vX.Y.Z` format (for example `v0.7.1`).

1. Ensure tests pass and docs/changelog are updated.
2. Create and push a release tag:

       git tag v0.7.1
       git push origin v0.7.1

3. Build distributions locally (optional preflight):

       hatchling build

4. Validate artifacts (optional preflight):

       python -m twine check dist/*

5. GitHub Actions handles PyPI publishing on pushed `v*` tags.

## Contributors

* v0.6.12: @einarnn
* v0.6.11: @musicinmybrain, @sstancu, @earies
* v0.6.10: @vnitinv, @omaxx, @einarnn, @musicinmybrain, @tonynii, @sstancu, Martin Volf, @fredgan, @avisom, Viktor Velichkin, @ogenstad, @earies
* v0.6.8: [Fred Gan](https://github.com/fredgan), @vnitinv, @kbijakowski, @iwanb, @badguy99, @liuyong, Andrew Mallory, William Lvory
* v0.6.7: @vnitinv, @chaitu-tk, @sidhujasminder, @crutcha, @markgoddard, @ganeshrn, @songxl, @doesitblend, @psikala, @xuxiaowei0512, @muffizone
* v0.6.6: @sstancu, @hemna, @ishayansheikh
* v0.6.4: @davidhankins, @mzagozen, @knobix, @markafarrell, @psikala, @moepman, @apt-itude, @yuekyang
* v0.6.3: @rdkls, @Anthony25, @rsmekala, @vnitinv, @siming85
* v0.6.2: @einarnn, @glennmatthews, @bryan-stripe, @nickylba
* v0.6.0: @einarnn
* v0.5.4: @adamcubel, Joel Teichroeb, @leopoul, Chase Garner, @budhadityabanerjee, @earies, @ganeshrn, @vnitinv, Siming Yuan, @mirceaaulinic, @stacywsmith, Xavier Hardy, @jwwilcox, @QijunPan, @avangel, @marekgr, @hugovk, @felixonmars, @dexteradeus
* v0.5.3: [Justin Wilcox](https://github.com/jwwilcox), [Stacy W. Smith](https://github.com/stacywsmith), [Mircea Ulinic](https://github.com/mirceaulinic), [Ebben Aries](https://github.com/earies), [Einar Nilsen-Nygaard](https://github.com/einarnn), [QijunPan](https://github.com/QijunPan)
* v0.5.2: [Nitin Kumar](https://github.com/vnitinv), [Kristian Larsson](https://github.com/plajjan), [palashgupta](https://github.com/palashgupta), [Jonathan Provost](https://github.com/JoProvost), [Jainpriyal](https://github.com/Jainpriyal), [sharang](https://github.com/sharang), [pseguel](https://github.com/pseguel), [nnakamot](https://github.com/nnakamot), [Алексей Пастухов](https://github.com/p-alik), [Christian Giese](https://github.com/GIC-de), [Peipei Guo](https://github.com/peipeiguo), [Time Warner Cable Openstack Team](https://github.com/twc-openstack)
* v0.4.7: [Einar Nilsen-Nygaard](https://github.com/einarnn), [Vaibhav Bajpai](https://github.com/vbajpai), Norio Nakamoto
* v0.4.6: [Nitin Kumar](https://github.com/vnitinv), [Carl Moberg](https://github.com/cmoberg), [Stavros Kroustouris](https://github.com/kroustou)
* v0.4.5: [Sebastian Wiesinger](https://github.com/sebastianw), [Vincent Bernat](https://github.com/vincentbernat), [Matthew Stone](https://github.com/bigmstone), [Nitin Kumar](https://github.com/vnitinv)
* v0.4.3: [Jeremy Schulman](https://github.com/jeremyschulman), [Ray Solomon](https://github.com/rsolomo), [Rick Sherman](https://github.com/shermdog), [subhak186](https://github.com/subhak186)
* v0.4.2: [katharh](https://github.com/katharh), [Francis Luong (Franco)](https://github.com/francisluong), [Vincent Bernat](https://github.com/vincentbernat), [Juergen Brendel](https://github.com/juergenbrendel), [Quentin Loos](https://github.com/Kent1), [Ray Solomon](https://github.com/rsolomo), [Sebastian Wiesinger](https://github.com/sebastianw), [Ebben Aries](https://github.com/earies)
* v0.4.1: [Jeremy Schulman](https://github.com/jeremyschulman), [Ebben Aries](https://github.com/earies), Juergen Brendel
