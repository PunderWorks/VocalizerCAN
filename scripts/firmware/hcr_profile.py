"""PlatformIO pre-script for the wrapper build (env:vocalizer).

Reads the HCR profile named by `custom_hcr_profile` and passes its addresses to the build as
defines (src/hw/hcr.h, src/hw/hooks.S, src/hw/header.c). After linking it writes firmware.bin,
the blob patch_hcr.py splices into HCR's hex, and, when HCR's hex is given (the HCR_HEX
environment variable or `custom_hcr_hex`), the patched image VocalizerCAN-<profile>.hex beside it.
"""
import os
import sys

Import('env')  # noqa: F821 (PlatformIO)

HERE = os.path.join(env.subst('$PROJECT_DIR'), 'scripts', 'firmware')  # noqa: F821
sys.path.insert(0, HERE)
import hcr_image  # noqa: E402

name = env.GetProjectOption('custom_hcr_profile')  # noqa: F821
profile = hcr_image.load_profile(name)
fn, reply = profile['functions'], profile['hooks']['reply']
displaced = hcr_image.halfwords(reply['expect'])
if not hcr_image.position_independent(displaced):
    sys.exit(f'{name}: the reply hook would move instructions that depend on where they run')

env.Append(  # noqa: F821
    CPPDEFINES=[
        ('HCR_PROFILE', '\\"%s\\"' % profile['name']),
        ('HCR_SETUP', fn['setup'] + 'u'),
        ('HCR_LOOP', fn['loop'] + 'u'),
        ('HCR_YIELD', fn['yield'] + 'u'),
        ('HCR_TOKEN', fn['token'] + 'u'),
        ('HCR_MILLIS_COUNT', profile['millis_count']['address'] + 'u'),
        ('HCR_REPLY_RESUME', hex(hcr_image.num(reply['address']) + 2 * len(displaced))),
        ('HCR_REPLY_DISPLACED', ','.join(hex(h) for h in displaced)),
    ],
    ASFLAGS=['-mfloat-abi=hard', '-mfpu=fpv5-d16'],
    CXXFLAGS=['-fno-exceptions', '-fno-rtti', '-fno-threadsafe-statics'],
    LINKFLAGS=['-mfloat-abi=hard', '-mfpu=fpv5-d16', '-nostartfiles', '--specs=nano.specs',
               '-Wl,-Map,$BUILD_DIR/firmware.map'],
)
# The bare Teensy 4 build leaves the host's archive tools in place.
env.Replace(  # noqa: F821
    AR='arm-none-eabi-ar',
    RANLIB='arm-none-eabi-gcc-ranlib',
    OBJCOPY='arm-none-eabi-objcopy',
    SIZETOOL='arm-none-eabi-size',
)


def after_link(source, target, env):
    elf = str(target[0])
    build = os.path.dirname(elf)
    binary = os.path.join(build, 'firmware.bin')
    env.Execute(f'"$OBJCOPY" -O binary "{elf}" "{binary}"')
    hcr_hex = os.environ.get('HCR_HEX') or env.GetProjectOption('custom_hcr_hex', '')
    if not hcr_hex:
        print('firmware.bin built. To patch HCR: set HCR_HEX to its hex, or run scripts/firmware/patch_hcr.py')
        return
    out = os.path.join(build, f"VocalizerCAN-{profile['name']}.hex")
    import patch_hcr
    if patch_hcr.main([hcr_hex, '-o', out, '--wrapper', binary]) != 0:
        env.Exit(1)


env.AddPostAction('$BUILD_DIR/${PROGNAME}.elf', after_link)  # noqa: F821
