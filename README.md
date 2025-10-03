# Nix package update checker

super hacky atm. would be nice to get this to work in an actually proper way

to store system & home manager packages for use in the script, add:

```nix
  environment.etc."current-home-manager-packages".text = let
    packages = builtins.map (p: "${p.name}") config.home-manager.users."admin".home.packages;

    sortedUnique = builtins.sort builtins.lessThan (pkgs.lib.lists.unique packages);
    formatted = pkgs.lib.strings.concatLines sortedUnique;
  in
    formatted;

  environment.etc."current-system-packages".text = let
    packages = builtins.map (p: "${p.name}") config.environment.systemPackages;

    sortedUnique = builtins.sort builtins.lessThan (pkgs.lib.lists.unique packages);
    formatted = pkgs.lib.strings.concatLines sortedUnique;
  in
    formatted;
```

to your `configuration.nix`

## preview

<img width="1075" height="605" alt="image" src="https://github.com/user-attachments/assets/6669a813-9f95-4e5a-aced-cc2a49aa1748" />
