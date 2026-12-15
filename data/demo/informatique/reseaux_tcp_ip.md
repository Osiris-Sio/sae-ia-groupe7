# Réseaux Informatiques : Modèle OSI et Adressage IPv4

## Les 7 couches du modèle OSI
1. Physique (bits, câbles, signal)
2. Liaison de données (trames Ethernet, adresses MAC)
3. Réseau (paquets IP, routage)
4. Transport (segments TCP fiables ou datagrammes UDP rapides)
5. Session (ouverture et maintien de session)
6. Présentation (encodage, chiffrement TLS)
7. Application (HTTP, DNS, SSH, SMTP)

## Exercice pratique d'adressage IPv4
Soit l'adresse IPv4 `192.168.10.45` avec le masque de sous-réseau `255.255.255.0` (`/24`) :
- **Adresse réseau** : `192.168.10.0`
- **Adresse de diffusion (broadcast)** : `192.168.10.255`
- **Plage d'hôtes utilisables** : de `192.168.10.1` à `192.168.10.254` (254 machines).
