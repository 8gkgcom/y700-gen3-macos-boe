# SPDX-License-Identifier: GPL-2.0-or-later
# Source: BOE desktop GUI helpers, for inclusion in an owner-approved session only.
# This helper is run only inside the signed-in owner's GUI, never at loginwindow.
# It only requests the system keyboard and checks the result. No synthetic typing.
boe_user() {
    [ "$(stat -f '%u' /dev/console)" = 501 ] || return 65
    launchctl asuser 501 /usr/bin/sudo -n -H -u '#501' -- "$@" </dev/null >/dev/null 2>&1
}
keyboard_process() {
    pgrep -u 501 -f '(^|/)Assistive Control( |$)' >/dev/null
}
boe_keyboard() {
    boe_user /private/var/ngpu/bin/boe-keyboard --show
    code=$?
    echo "BOE radio: keyboard request $code"
    if [ "$code" = 0 ]; then
        sleep 5
        if ! keyboard_process; then
            boe_user /usr/bin/open -b com.apple.inputmethod.AssistiveControl
            echo "BOE radio: keyboard launch $?"
            sleep 4
        fi
        if keyboard_process; then return 0; fi
    fi
    if [ "$(stat -f '%u' /dev/console)" = 501 ]; then
        # Keep the system settings available for a manual switch if the OS disallows this preference.
        boe_user /usr/bin/open 'x-apple.systempreferences:com.apple.preference.universalaccess?Keyboard'
        echo "BOE radio: keyboard settings $?"
    fi
}
