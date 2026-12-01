# Recreate the vendor archive after a version bump:
#   tar xf lk-jwt-service-VERSION.tar.gz && cd lk-jwt-service-VERSION
#   rm -f rust-toolchain.toml rust-toolchain
#   cargo vendor --locked vendor
#   tar -C . -cf - vendor | zstd -T0 -10 -o ../lk-jwt-service-VERSION-vendor.tar.zst
#   abb store lk-jwt-service-VERSION.tar.gz lk-jwt-service-VERSION-vendor.tar.zst
#
# Cargo.toml says version 0.6.0. The RPM version is the Git tag.
# Do not use BuildSystem: cargo. Its prep drops Cargo.lock and expects
# the system crate registry. This package vendors crates and keeps the lock.
# Build only -p lk-jwt-service. The workspace also contains e2e tests that
# need a network.
#
# reqwest's "rustls" feature enables aws-lc. The service installs ring
# (src/main.rs) and depends on rustls with that feature. aws-lc-sys then
# passes -Wa,--debug-prefix-map, which clang's assembler rejects. The patch
# selects reqwest's rustls-no-provider feature: OS certificate checks stay,
# and ring is the only crypto provider. jsonwebtoken's aws-lc dev-dependency
# stays out because the build passes -Z avoid-dev-deps.

%undefine _debugsource_packages
%global debug_package %{nil}

Name:		lk-jwt-service
Version:	0.10.0
Release:	1
Summary:	MatrixRTC authorization for a LiveKit SFU
License:	AGPL-3.0-only
Group:		System/Servers
URL:		https://github.com/element-hq/lk-jwt-service
Source0:	https://github.com/element-hq/lk-jwt-service/archive/refs/tags/v%{version}.tar.gz#/lk-jwt-service-%{version}.tar.gz
Source1:	lk-jwt-service-%{version}-vendor.tar.zst
Source2:	lk-jwt-service.sysconfig
Source3:	lk-jwt-service.service
Source4:	lk-jwt-setup
Source5:	synapse-lk-jwt.conf
Source6:	nginx-livekit.localhost.conf
Source7:	README.omv
Patch0:		lk-jwt-service-ring.patch

BuildRequires:	cargo
BuildRequires:	clang
BuildRequires:	rust
BuildRequires:	rust-packaging
BuildRequires:	zstd
Requires:	livekit
Requires:	openssl
Requires(post):	systemd
Requires(posttrans):	systemd

%description
lk-jwt-service decides who may join a LiveKit room for a Matrix call and
tells Element which SFU to use. Element Web already includes the call
widget. This service is what was missing.

With the defaults, browsers on this machine reach LiveKit at
127.0.0.1. When Synapse 1.166 or newer is installed, the first start
writes /etc/synapse/conf.d/matrix-rtc.yaml and an application-service
registration. Set SYNAPSE_SERVER_NAME before starting Synapse. See
README.omv.

%prep
%autosetup -n lk-jwt-service-%{version} -p1
/usr/bin/rpmuncompress -x %{SOURCE1}
rm -f rust-toolchain.toml rust-toolchain
%cargo_prep -v vendor

%build
# %%cargo_build treats -p as its own option. The workspace also contains
# e2e tests, so the package is selected on the cargo command line.
export CARGO_NET_OFFLINE=true
%{__cargo} build %{__cargo_common_opts} --locked --profile rpm -p lk-jwt-service

%install
install -D -m 0755 target/release/lk-jwt-service %{buildroot}%{_bindir}/lk-jwt-service
install -D -m 0755 target/release/healthcheck %{buildroot}%{_bindir}/lk-jwt-service-healthcheck
install -D -m 0755 %{SOURCE4} %{buildroot}%{_libexecdir}/lk-jwt-setup
install -D -m 0644 %{SOURCE3} %{buildroot}%{_unitdir}/lk-jwt-service.service
install -D -m 0644 %{SOURCE5} %{buildroot}%{_unitdir}/synapse.service.d/lk-jwt.conf
install -D -m 0644 %{SOURCE2} %{buildroot}%{_sysconfdir}/sysconfig/lk-jwt-service
install -D -m 0644 %{SOURCE6} %{buildroot}%{_datadir}/lk-jwt-service/nginx-livekit.localhost.conf
install -d -m 0755 %{buildroot}%{_sysconfdir}/lk-jwt-service
touch %{buildroot}%{_sysconfdir}/lk-jwt-service/environment
touch %{buildroot}%{_sysconfdir}/lk-jwt-service/registration.yaml
mkdir -p %{buildroot}%{_sysusersdir}
cat >%{buildroot}%{_sysusersdir}/lk-jwt-service.conf <<'EOF'
u	lk-jwt	-	"MatrixRTC LiveKit authorization"	/var/lib/lk-jwt-service	%{_bindir}/nologin
m	lk-jwt	livekit
EOF
cp -p %{SOURCE7} README.omv

%post
# The sysusers file trigger runs after %%posttrans. The livekit group has
# to exist before the 'm' line, and the user has to exist before the
# service starts.
systemd-sysusers %{_sysusersdir}/livekit.conf %{_sysusersdir}/lk-jwt-service.conf >/dev/null 2>&1 || :

%posttrans
systemctl daemon-reload >/dev/null 2>&1 || :
systemctl enable --now livekit.service >/dev/null 2>&1 || :
systemctl enable --now lk-jwt-service.service >/dev/null 2>&1 || :
if [ "${1:-1}" -gt 1 ]; then
	systemctl try-restart livekit.service >/dev/null 2>&1 || :
	systemctl try-restart lk-jwt-service.service >/dev/null 2>&1 || :
fi
if [ -f %{_sysconfdir}/synapse/conf.d/matrix-rtc.yaml ]; then
	systemctl try-restart synapse.service >/dev/null 2>&1 || :
fi

%postun
if [ "$1" = 0 ]; then
	systemctl disable --now lk-jwt-service.service >/dev/null 2>&1 || :
fi

%files
%license LICENSE LICENSE-COMMERCIAL
%doc README.md README.omv
%{_bindir}/lk-jwt-service
%{_bindir}/lk-jwt-service-healthcheck
%{_libexecdir}/lk-jwt-setup
%{_unitdir}/lk-jwt-service.service
%{_unitdir}/synapse.service.d/lk-jwt.conf
%{_sysusersdir}/lk-jwt-service.conf
%{_datadir}/lk-jwt-service/nginx-livekit.localhost.conf
%config(noreplace) %{_sysconfdir}/sysconfig/lk-jwt-service
%dir %{_sysconfdir}/lk-jwt-service
%ghost %config(noreplace) %{_sysconfdir}/lk-jwt-service/environment
%ghost %config(noreplace) %{_sysconfdir}/lk-jwt-service/registration.yaml
