if status is-interactive
    set -Ux PAGER less
    set -Ux EDITOR nvim
    set -Ux VISUAL nvim
    set -U fish_greeting
    # Bootstrapping fisher
    if ! test -f $XDG_CONFIG_HOME/fish/functions/fisher.fish
        curl -sL https://git.io/fisher | source && fisher install jorgebucaran/fisher
        source $XDG_CONFIG_HOME/fish/install_plugins.fish
    end
    set -a PATH $HOME/.local/bin

    if test -f $HOME/.cargo/env
        bass source $HOME/.cargo/env
    end
    if test -e $XDG_CONFIG_HOME/emacs/bin
        set -a PATH $XDG_CONFIG_HOME/emacs/bin
    end
    fish_add_path /opt/Aldec/Riviera-PRO-2026.04-x64/bin

    set -Ux QT_QPA_PLATFORM xcb
    set -Ux LM_LICENSE_FILE 27009@localhost:1702@localhost:7788@localhost
    set -Ux SNPSLMD_LICENSE_FILE 1702@localhost
    set -Ux SYNPLCTYD_LICENSE_FILE 1702@localhost
    set -Ux SALT_LICENSE_SERVER 1702@localhost
    set -Ux DEFAULT_SIMULATOR riviera_pro

    set -Ux nvm_default_version lts
    
    # Set the color scheme to gruvbox
    #theme_gruvbox dark hard
    source $XDG_CONFIG_HOME/fish/themes/tokyonight-night.fish

    # Commands to run in interactive sessions can go here
    if test -f $XDG_CONFIG_HOME/fish/fish_aliases.fish
        source $XDG_CONFIG_HOME/fish/fish_aliases.fish
    end

    # Start vim mode
    fish_vi_key_bindings
    for mode in (bind -L)
        bind -M $mode alt-t "tmux_sessionizer"
        bind -M $mode alt-g "lazygit"
    end

end


# Added by Antigravity CLI installer
set -gx PATH "/home/pgrogan/.local/bin" $PATH
