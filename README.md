Ce qui ne fonctionne pas : 
- La qtable des hormones, elle ne persiste pas autant que je le pensais et les fourmis ne reviennent pas plus souvent au nid (ça reste autant random que si elle partait)
- Les exploratrices se bloquent parfois, je devrais les faire atomiser pour punir l'ia et insister sur le mouvement h24

Les effets remarqués sur un large groupe de fourmis (1000 échantillons):
![img.png](img.png)
Elles ne s'éparpillent pas et meurt en groupe, c'est jolie car c'est comme une famille, du coup je présume que la qtable des fourmis ne fonctionne pas correctement (mauvaise répartition de la logique)
![img_1.png](img_1.png)
L'erreur (dans smart_program->update_q()) se situe probablement au niveau des params dans add_delta le delta * 3 est trop faible pour indiquer le nid au fourmis...

## Pour lancer l'application

Il faut installer les dépendances (avec pip ou autre si vous avez)
Et il suffit simplement de lancer l'endpoint main.py
```bash
pip install -r requirements.txt
python3 main.py
```

## Customisation

C'est super simple, il suffit de cliquer sur le texte pour modifier la valeur
![img_2.png](img_2.png)
Et on start l'app ! 
