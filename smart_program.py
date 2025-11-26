import numpy as np
import random
import time
import threading

from univers import Map, Point, Nest, Food, Trap, Wall, Pheromone, AntCategory, AntState


class SimulationController:
    """
    Moteur de simulation + Q-learning.
    """
    # droite, gauche, bas, haut
    ACTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]

    def __init__(self, custom_speed: float):
        print(f"[SimulationController] __init__ speed={custom_speed}")
        self.running = False
        self.paused = False
        self.speed = custom_speed

        self.world = None            # type: Map | None
        self.pheromone = None        # type: Pheromone | None
        self.ants = []
        self.lock = threading.Lock()

        # Deux Q-tables globales : vers nourriture, vers nid
        # dict[(x, y)] -> [Q_right, Q_left, Q_down, Q_up]
        self.q_table_food = {}
        self.q_table_nest = {}

        self.time = 0
        self.max_time = 1_000_000_000

    # --------------------------------
    #  CONFIG DU MONDE
    # --------------------------------
    def configure_world(
        self,
        width: int,
        height: int,
        food_sources: int,
        traps: int,
        walls: int,
        nb_ant_explo: int,
        nb_ant_recol: int,
        nb_ant_comba: int
    ):
        """Initialisation de l'univers."""
        print(
            f"[configure_world] Starting configuration: {width}x{height}, "
            f"foods={food_sources}, traps={traps}, walls={walls}, "
            f"ants(explo/recol/comba)={nb_ant_explo}/{nb_ant_recol}/{nb_ant_comba}"
        )
        self.world = Map(width, height)
        self.world.nest = Nest(Point(width // 2, height // 2))
        print(f"[configure_world] Nest placed at {self.world.nest.pos}")

        # murs
        self.world.walls.clear()
        for _ in range(walls):
            p = Point(random.randint(0, width - 1), random.randint(0, height - 1))
            if p == self.world.nest.pos:
                continue
            if not self.world.is_wall(p):
                self.world.walls.append(Wall(p))

        # nourriture
        self.world.foods.clear()
        for i in range(food_sources):
            p = Point(random.randint(0, width - 1), random.randint(0, height - 1))
            if self.world.is_wall(p) or p == self.world.nest.pos:
                continue
            self.world.foods.append(Food(p, 10000))
            print(f"[configure_world] Food #{i} at {p} (qty=10000)")

        # pièges
        self.world.traps.clear()
        for i in range(traps):
            p = Point(random.randint(0, width - 1), random.randint(0, height - 1))
            if self.world.is_wall(p) or p == self.world.nest.pos:
                continue
            self.world.traps.append(Trap(p))
            print(f"[configure_world] Trap #{i} at {p}")

        # phéromones
        self.pheromone = Pheromone(self.world)
        print("[configure_world] Pheromone system initialized")

        # fourmis
        self.ants.clear()
        for _ in range(nb_ant_explo):
            self.ants.append(AntCategory.exploratrice(self.world.nest.pos))
        for _ in range(nb_ant_recol):
            self.ants.append(AntCategory.recolteuse(self.world.nest.pos))
        for _ in range(nb_ant_comba):
            self.ants.append(AntCategory.combattante(self.world.nest.pos))

        print(
            f"[configure_world] World configured: ants={len(self.ants)}, "
            f"walls={len(self.world.walls)}, foods={len(self.world.foods)}, traps={len(self.world.traps)}"
        )

        # reset Q-tables et temps
        self.q_table_food.clear()
        self.q_table_nest.clear()
        self.time = 0

    def toggle_pause(self):
        with self.lock:
            self.paused = not self.paused
            print(f"[toggle_pause] paused -> {self.paused}")

    def set_speed(self, s: float):
        """
        Change la vitesse de manière safe :
        - jamais en dessous de 0.1
        - jamais au-dessus de 200 (pour ne pas freeze la GUI)
        """
        with self.lock:
            old = self.speed
            self.speed = max(0.1, min(s, 200.0))
            print(f"[set_speed] speed changed from {old} to {self.speed}")

    def reset(self):
        with self.lock:
            print("[reset] Resetting simulation state")
            self.running = False
            self.paused = True
            self.world = None
            self.ants.clear()
            self.pheromone = None
            self.q_table_food.clear()
            self.q_table_nest.clear()
            self.time = 0
            print("[reset] Reset complete")

    # --------------------------------
    #   Q-LEARNING HELPERS
    # --------------------------------
    def get_state(self, ant):
        return ant.position.x, ant.position.y

    def _get_table_for_ant(self, ant):
        if hasattr(ant, "state") and ant.state == AntState.RETURNING_NEST:
            return self.q_table_nest
        else:
            return self.q_table_food

    def _init_state_if_needed(self, table, state):
        if state not in table:
            table[state] = [0.0 for _ in self.ACTIONS]

    def get_action_index_from_move(self, dx, dy):
        for idx, (ax, ay) in enumerate(self.ACTIONS):
            if ax == dx and ay == dy:
                return idx
        return 0  # fallback

    def choose_action(self, ant):
        table = self._get_table_for_ant(ant)
        state = self.get_state(ant)
        self._init_state_if_needed(table, state)

        q_values = list(table[state])

        # Petit biais directionnel vers le nid quand on est en retour
        if hasattr(ant, "state") and ant.state == AntState.RETURNING_NEST and self.world:
            nx, ny = self.world.nest.pos.x, self.world.nest.pos.y
            ax, ay = ant.position.x, ant.position.y
            dx = nx - ax
            dy = ny - ay
            pref_x = 1 if dx > 0 else (-1 if dx < 0 else 0)
            pref_y = 1 if dy > 0 else (-1 if dy < 0 else 0)
            for idx, (mx, my) in enumerate(self.ACTIONS):
                if (mx == pref_x and pref_x != 0) or (my == pref_y and pref_y != 0):
                    q_values[idx] += 0.2  # léger bonus

        epsilon = ant.qparams.epsilon
        if np.random.rand() < epsilon:
            return np.random.randint(len(self.ACTIONS))
        else:
            return int(np.argmax(q_values))

    def update_q(self, ant, state, action_idx, reward, next_state):
        """
        Met à jour la Q-table de la fourmi et laisse des phéromones.
        """
        table = self._get_table_for_ant(ant)
        self._init_state_if_needed(table, state)
        self._init_state_if_needed(table, next_state)

        alpha = ant.qparams.alpha
        gamma = ant.qparams.gamma

        old_q = table[state][action_idx]
        best_next = max(table[next_state])
        new_q = old_q + alpha * (reward + gamma * best_next - old_q)
        table[state][action_idx] = new_q

        delta = new_q - old_q
        if self.pheromone and delta != 0.0:
            pos = Point(state[0], state[1])
            # On renforce plus fortement les phéromones vers le nid
            if hasattr(ant, "state") and ant.state == AntState.RETURNING_NEST:
                self.pheromone.add_delta(pos, delta * 3.0, towards="nest")
            else:
                self.pheromone.add_delta(pos, delta, towards="food")

    def remove_ant(self, ant):
        if ant in self.ants:
            self.ants.remove(ant)

    # --------------------------------
    #   VISION : marquer les pièges autour
    # --------------------------------
    def process_fov_traps(self, ant):
        """
        Utilise la vision (FOV=1) pour pénaliser les cases mortelles autour
        sans vraiment s'y déplacer.
        """
        if ant.fov.radius <= 0 or not self.world:
            return
        x, y = ant.position.x, ant.position.y
        neighbors = [
            (x + 1, y),
            (x - 1, y),
            (x, y + 1),
            (x, y - 1),
        ]
        for nx, ny in neighbors:
            p = Point(nx, ny)
            if not self.world.in_bounds(p):
                continue
            if self.world.is_trap(p):
                state = (x, y)
                next_state = (nx, ny)
                fake_action_idx = 0
                self.update_q(ant, state, fake_action_idx, Pheromone.REWARD_TRAP, next_state)

    # --------------------------------
    #   STEP PRINCIPAL
    # --------------------------------
    def step(self):
        if not self.world:
            return

        self.time += 1
        if self.time >= self.max_time:
            print("[step] Temps max atteint, arrêt de la simulation.")
            self.running = False
            return

        ants_to_remove = []

        for ant in list(self.ants):
            ant.tick(1)
            if not ant.can_move():
                continue

            # Vision des pièges
            self.process_fov_traps(ant)

            # 1) CAS PRIORITAIRE : fourmi porte de la nourriture → retour forcé au nid
            if hasattr(ant, "state") and ant.state == AntState.RETURNING_NEST and self.world:
                nest = self.world.nest.pos
                ax, ay = ant.position.x, ant.position.y

                dx = 0
                dy = 0
                if nest.x > ax:
                    dx = 1
                elif nest.x < ax:
                    dx = -1
                elif nest.y > ay:
                    dy = 1
                elif nest.y < ay:
                    dy = -1

                next_pos = Point(ax + dx, ay + dy).clamp(self.world.width, self.world.height)

                # Mur → on ne bouge pas, petite pénalité (on pourrait mettre -50 si tu veux les décoller plus fort)
                if self.world.is_wall(next_pos):
                    next_pos = ant.position
                    reward = Pheromone.REWARD_OTHER
                    state = self.get_state(ant)
                    next_state = (next_pos.x, next_pos.y)
                    action_idx = self.get_action_index_from_move(dx, dy)
                    self.update_q(ant, state, action_idx, reward, next_state)
                    ant.start_move_cooldown()
                    continue

                # Piège → mort et grosse pénalité
                if self.world.is_trap(next_pos):
                    reward = Pheromone.REWARD_TRAP
                    state = self.get_state(ant)
                    next_state = (next_pos.x, next_pos.y)
                    action_idx = self.get_action_index_from_move(dx, dy)
                    self.update_q(ant, state, action_idx, reward, next_state)
                    ants_to_remove.append(ant)
                    continue

                # Arrivée au nid → dépôt
                reward = Pheromone.REWARD_OTHER
                if next_pos == self.world.nest.pos:
                    deposited = ant.drop_all()
                    self.world.nest.food_stored += deposited
                    reward = Pheromone.REWARD_NEST

                state = self.get_state(ant)
                next_state = (next_pos.x, next_pos.y)
                action_idx = self.get_action_index_from_move(dx, dy)
                self.update_q(ant, state, action_idx, reward, next_state)

                ant.position = next_pos
                ant.start_move_cooldown()
                if hasattr(ant, "update_state"):
                    ant.update_state()
                continue  # on ne passe pas par le Q-learning "classique"

            # 2) CAS NORMAL : recherche de nourriture ou déplacement sans charge
            state = self.get_state(ant)
            action_idx = self.choose_action(ant)
            dx, dy = self.ACTIONS[action_idx]

            proposed_pos = Point(ant.position.x + dx, ant.position.y + dy).clamp(
                self.world.width, self.world.height
            )

            # Mur → on ne bouge pas, pénalité légère pour éviter de rester collé
            if self.world.is_wall(proposed_pos):
                next_pos = ant.position
                reward = -10  # au lieu de 0 → les incite à se décoller
            else:
                next_pos = proposed_pos

                # Piège → mort
                if self.world.is_trap(next_pos):
                    reward = Pheromone.REWARD_TRAP
                    next_state = (next_pos.x, next_pos.y)
                    self.update_q(ant, state, action_idx, reward, next_state)
                    ants_to_remove.append(ant)
                    continue

                # Nourriture
                elif self.world.is_food(next_pos):
                    food_obj = self.world.get_food_at(next_pos)
                    reward = Pheromone.REWARD_OTHER
                    if food_obj is not None and hasattr(ant, "state") and ant.state == AntState.SEARCHING_FOOD:
                        taken = ant.pick_food(food_obj.qte)
                        food_obj.qte -= taken
                        if taken > 0:
                            reward = Pheromone.REWARD_FOOD
                        if food_obj.qte <= 0:
                            self.world.foods.remove(food_obj)

                # Nid (cas où la fourmi arriverait au nid sans charge ou par hasard)
                elif self.world.nest and next_pos == self.world.nest.pos:
                    reward = Pheromone.REWARD_OTHER
                    if ant.food_load > 0:
                        deposited = ant.drop_all()
                        self.world.nest.food_stored += deposited
                        reward = Pheromone.REWARD_NEST

                else:
                    reward = Pheromone.REWARD_OTHER

            next_state = (next_pos.x, next_pos.y)
            self.update_q(ant, state, action_idx, reward, next_state)

            ant.position = next_pos
            ant.start_move_cooldown()
            if hasattr(ant, "update_state"):
                ant.update_state()

        # retirer les fourmis mortes
        for dead in ants_to_remove:
            self.remove_ant(dead)

        # appliquer les deltas de phéromones + dissipation
        if self.pheromone:
            self.pheromone.flush()
        # dissipation un peu plus rapide pour que la map reste lisible
        self.world.decay_pheromones(decay_rate=0.05)

        # condition d'arrêt : plus de nourriture
        if self.world.total_food_amount() <= 0:
            print("[step] Toute la nourriture a été récoltée, arrêt de la simulation.")
            self.running = False

    # --------------------------------
    #   BOUCLE MOTEUR
    # --------------------------------
    def run(self):
        """Boucle moteur dans un thread séparé."""
        print("[run] Engine thread starting")
        self.running = True
        while self.running:
            with self.lock:
                if not self.paused and self.world:
                    self.step()

            # IMPORTANT : temps de pause minimum pour ne pas geler la GUI
            # self.speed = "facteur d'accélération de la simulation", mais on impose un sleep minimal de 2ms
            sleep_time = 1.0 / max(0.1, self.speed)
            sleep_time = max(0.002, sleep_time)  # 2 ms min
            time.sleep(sleep_time)

        print("[run] Engine thread exiting")
