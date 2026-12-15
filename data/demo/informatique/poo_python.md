# Programmation Orientée Objet en Python

## Principes fondamentaux
- **Encapsulation** : protection des attributs internes (`_solde`, `@property`) pour garantir la cohérence des données d'un objet.
- **Héritage** : factorisation de comportement dans une classe mère et spécialisation dans une classe fille via `super().__init__()`.
- **Polymorphisme** : redéfinition d'une même méthode (`calculer_aire()`, `afficher()`) selon le type concret de l'objet manipulé.

## Bonnes pratiques de conception
1. Privilégier la composition à l'héritage multiple complexe.
2. Utiliser `@dataclass` pour modéliser proprement des structures de données typées.
3. Documenter les responsabilités de chaque classe et tester les méthodes publiques indépendamment.
