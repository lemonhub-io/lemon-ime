// Loaded inside GNOME Shell's GJS runtime.
import Gio from 'gi://Gio';

export class CandidateTheme {
    constructor(actor, settings) {
        this.actor = actor;
        this.settings = settings;
        this.desktop = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this.onTheme = this.settings.connect('changed::theme', () => this.apply());
        this.onDesktop = this.desktop.connect('changed::color-scheme', () => this.apply());
        this.apply();
    }

    apply() {
        const theme = this.settings.get_string('theme');
        const dark = theme === 'dark' ||
            (theme === 'system' && this.desktop.get_string('color-scheme') === 'prefer-dark');
        this.actor.remove_style_class_name(dark ? 'qingning-light' : 'qingning-dark');
        this.actor.add_style_class_name(dark ? 'qingning-dark' : 'qingning-light');
    }

    destroy() {
        this.settings.disconnect(this.onTheme);
        this.desktop.disconnect(this.onDesktop);
    }
}
