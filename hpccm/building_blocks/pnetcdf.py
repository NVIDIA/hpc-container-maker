# Copyright (c) 2018, NVIDIA CORPORATION.  All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# pylint: disable=invalid-name, too-few-public-methods
# pylint: disable=too-many-instance-attributes

"""PnetCDF building block"""


from packaging.version import Version
import posixpath

import hpccm.config
import hpccm.templates.downloader
import hpccm.templates.envvars
import hpccm.templates.ldconfig

from hpccm.building_blocks.base import bb_base
from hpccm.building_blocks.generic_autotools import generic_autotools
from hpccm.building_blocks.packages import packages
from hpccm.common import linux_distro
from hpccm.primitives.comment import comment
from hpccm.toolchain import toolchain

class pnetcdf(bb_base, hpccm.templates.downloader, hpccm.templates.envvars,
              hpccm.templates.ldconfig):
    """The `pnetcdf` building block downloads, configures, builds, and
    installs the
    [PnetCDF](http://cucis.ece.northwestern.edu/projects/PnetCDF/index.html)
    component.

    Args:
        annotate: Boolean flag to specify whether to include annotations
            (labels).  The default is False.
        branch: Git branch to clone when `repository` is set.  If omitted,
            use the repository's default branch.
        check: Boolean flag to specify whether the `make check` step
            should be performed.  The default is False.
        commit: Git commit to check out when `repository` is set.  By
            default the latest commit is used.
        configure_opts: List of options to pass to `configure`.  The
            default values are `--enable-shared`.
        disable_FEATURE: Flags to control disabling features when
            configuring.  For instance, `disable_foo=True` maps to
            `--disable-foo`.  Underscores in the parameter name are converted
            to dashes.
        enable_FEATURE[=ARG]: Flags to control enabling features when
            configuring.  For instance, `enable_foo=True` maps to
            `--enable-foo` and `enable_foo='yes'` maps to `--enable-foo=yes`.
            Underscores in the parameter name are converted to dashes.
        environment: Boolean flag to specify whether the environment
            (`CPATH`, `LD_LIBRARY_PATH`, `LIBRARY_PATH`, and `PATH`) should be
            modified to include PnetCDF. The default is True.
        ldconfig: Boolean flag to specify whether the PnetCDF library
            directory should be added dynamic linker cache.  If False, then
            `LD_LIBRARY_PATH` is modified to include the PnetCDF library
            directory. The default value is False.
        ospackages: List of OS packages to install prior to configuring
            and building.  The default values are `file`, `m4`, `make`,
            `perl`, `tar`, and `wget`.  Git builds use `autoconf`, `automake`,
            `ca-certificates`, `git`, and `libtool` in place of `tar` and `wget`.
        prefix: The top level install location.  The default value is
            `/usr/local/pnetcdf`.
        repository: Set to True to build the latest development sources from
            `https://github.com/Parallel-NetCDF/PnetCDF.git`, or specify a
            Git repository URL.  Use a base image with sufficiently recent
            [Autotools](https://github.com/Parallel-NetCDF/PnetCDF#build-pnetcdf-using-source-codes-of-this-development-repository).
            By default the release specified by `version` is used.
        toolchain: The toolchain object.  A MPI compiler toolchain must be
            used.  The default is to use the standard MPI compiler wrappers,
            e.g., `CC=mpicc`, `CXX=mpicxx`, etc.
        version: The version of PnetCDF source to download.  The default
            value is `1.12.1`.
        with_PACKAGE[=ARG]: Flags to control optional packages when
            configuring.  For instance, `with_foo=True` maps to `--with-foo`
            and `with_foo='/usr/local/foo'` maps to
            `--with-foo=/usr/local/foo`.  Underscores in the parameter name
            are converted to dashes.
        without_PACKAGE: Flags to control optional packages when
            configuring.  For instance `without_foo=True` maps to
            `--without-foo`.  Underscores in the parameter name are converted
            to dashes.

    Examples:
        ```python
        pnetcdf(prefix='/opt/pnetcdf/1.10.0', version='1.10.0')
        ```

        ```python
        pnetcdf(repository=True)
        ```

        ```python
        ompi = openmpi(...)
        pnetcdf(toolchain=ompi.toolchain, ...)
        ```

    """

    def __init__(self, **kwargs):

        super(pnetcdf, self).__init__(**kwargs)

        self.__baseurl = kwargs.get('baseurl', 'https://parallel-netcdf.github.io/Release')
        self.__configure_opts = kwargs.pop('configure_opts',
                                           ['--enable-shared'])
        default_packages = ['file', 'm4', 'make', 'perl']
        if self.repository:
            # Git checkouts need the GIO submodule and a generated configure.
            default_packages.extend(['autoconf', 'automake', 'ca-certificates',
                                     'git', 'libtool'])
            kwargs.setdefault('recursive', True)
            kwargs.setdefault('preconfigure', ['autoreconf -i'])
        else:
            default_packages.extend(['tar', 'wget'])
        self.__ospackages = kwargs.pop('ospackages', default_packages)
        self.__prefix = kwargs.pop('prefix', '/usr/local/pnetcdf')
        self.__runtime_ospackages = [] # Filled in by __distro()
        self.__toolchain = kwargs.pop('toolchain',
                                      toolchain(CC='mpicc', CXX='mpicxx',
                                                F77='mpif77', F90='mpif90',
                                                FC='mpifort'))
        self.__version = kwargs.get('version', '1.12.1')

        # Set the Linux distribution specific parameters
        self.__distro()

        # Set the download specific parameters
        self.__download()
        kwargs['repository'] = self.repository
        kwargs['url'] = self.url

        # Set the environment variables
        self.environment_variables['CPATH'] = '{}:$CPATH'.format(
            posixpath.join(self.__prefix, 'include'))
        self.environment_variables['LIBRARY_PATH'] = '{}:$LIBRARY_PATH'.format(
            posixpath.join(self.__prefix, 'lib'))
        self.environment_variables['PATH'] = '{}:$PATH'.format(
            posixpath.join(self.__prefix, 'bin'))
        if not self.ldconfig:
            self.environment_variables['LD_LIBRARY_PATH'] = '{}:$LD_LIBRARY_PATH'.format(posixpath.join(self.__prefix, 'lib'))

        # Setup build configuration
        self.__bb = generic_autotools(
            annotations={} if self.repository else {'version': self.__version},
            base_annotation=self.__class__.__name__,
            comment=False,
            configure_opts=self.__configure_opts,
            devel_environment=self.environment_variables,
            # For some compilers, --enable-shared leads to the following error:
            #   GEN      libpnetcdf.la
            # /usr/bin/ld: .libs/libpnetcdf.lax/libf77.a/strerrnof.o: relocation R_X86_64_32 against `.data' can not be used when making a shared object; recompile with -fPIC
            # .libs/libpnetcdf.lax/libf77.a/strerrnof.o: error adding symbols: Bad value
            # Apply the workaround
            postconfigure=['sed -i -e \'s#pic_flag=""#pic_flag=" -fpic -DPIC"#\' -e \'s#wl=""#wl="-Wl,"#\' libtool'] if '--enable-shared' in self.__configure_opts else None,
            prefix=self.__prefix,
            runtime_environment=self.environment_variables,
            toolchain=self.__toolchain,
            **kwargs)

        # Container instructions
        if self.repository:
            ref = self.commit or self.branch
            self += comment('PnetCDF {}'.format(self.repository) +
                            (' {}'.format(ref) if ref else ''))
        else:
            self += comment('PnetCDF version {}'.format(self.__version))
        self += packages(ospackages=self.__ospackages)
        self += self.__bb

    def __distro(self):
        """Based on the Linux distribution, set values accordingly.  A user
        specified value overrides any defaults."""

        if hpccm.config.g_linux_distro == linux_distro.UBUNTU:
            self.__runtime_ospackages = ['libatomic1']
        elif hpccm.config.g_linux_distro == linux_distro.CENTOS:
            pass
        else: # pragma: no cover
            raise RuntimeError('Unknown Linux distribution')

    def __download(self):
        """Set download source based on user parameters"""

        if self.repository is True:
            self.repository = 'https://github.com/Parallel-NetCDF/PnetCDF.git'
        if self.repository:
            return

        # Version 1.11.0 changed the package name
        if Version(self.__version) >= Version('1.11.0'):
            pkgname = 'pnetcdf'
        else:
            pkgname = 'parallel-netcdf'
        tarball = '{0}-{1}.tar.gz'.format(pkgname, self.__version)
        self.url = '{0}/{1}'.format(self.__baseurl, tarball)

    def runtime(self, _from='0'):
        """Generate the set of instructions to install the runtime specific
        components from a build in a previous stage.

        Examples:
            ```python
            p = pnetcdf(...)
            Stage0 += p
            Stage1 += p.runtime()
            ```
        """
        self.rt += comment('PnetCDF')
        if self.__runtime_ospackages:
            self.rt += packages(ospackages=self.__runtime_ospackages)
        self.rt += self.__bb.runtime(_from=_from)
        return str(self.rt)
