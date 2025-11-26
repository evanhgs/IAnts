import numpy as np
import random
import time
import threading
from univers import Map, Point, Nest, Food, Trap, Wall, Pheromone, AntCategory, AntState


class SimulationController:
    """
    Endpoint entre la GUI et le moteur logique.
    """
    ACTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]

    def __init__(self, custom_speed: float):
        print(f"[SimulationController] __init__ speed={custom_speed}")
        self.running = False
        self.paused = False
        self.speed = custom_speed
        self.world = None
        self.pheromone = None
        self.ants = []
        self.lock = threading.Lock()
        self.q_table = {}

    def configure_world(self, width:int, height:int, food_sources:int, traps:int, walls:int, nb_ant_explo:int, nb_ant_recol:int, nb_ant_comba:int):
        """default value ex: 128, 64, 10, 20, 100, 6, 6, 2"""
        print(f"[configure_world] Starting configuration: {width}x{height}, foods={food_sources}, traps={traps}, walls={walls}, ants(explo/recol/comba)={nb_ant_explo}/{nb_ant_recol}/{nb_ant_comba}")
        self.world = Map(width, height)
        self.world.nest = Nest(Point(width // 2, height // 2))
        print(f"[configure_world] Nest placed at {self.world.nest.pos}")

        self.world.walls.clear()
        for i in range(walls):
            p = Point(random.randint(0, width -1), random.randint(0, height -1))
            self.world.walls.append(Wall(p))
            if i < walls:
                print(f"[configure_world] Wall #{i} at {p}")
        print(f"[configure_world] ... total walls = {walls}")

        self.world.foods.clear()
        for i in range(food_sources):
            p = Point(random.randint(0, width - 1), random.randint(0, height - 1))
            self.world.foods.append(Food(p, 10000))
            print(f"[configure_world] Food #{i} at {p} (qty=10000)")

        self.world.traps.clear()
        for i in range(traps):
            p = Point(random.randint(0, width - 1), random.randint(0, height - 1))
            self.world.traps.append(Trap(p))
            print(f"[configure_world] Trap #{i} at {p}")

        self.pheromone = Pheromone(self.world)
        print(f"[configure_world] Pheromone system initialized")

        self.ants.clear()
        for i in range(nb_ant_explo):
            ant = AntCategory.exploratrice(self.world.nest.pos)
            self.ants.append(ant)
            print(f"[configure_world] Exploratrice #{i} created at {ant.position}")
        for i in range(nb_ant_recol):
            ant = AntCategory.recolteuse(self.world.nest.pos)
            self.ants.append(ant)
            print(f"[configure_world] Recolteuse #{i} created at {ant.position}")
        for i in range(nb_ant_comba):
            ant = AntCategory.combattante(self.world.nest.pos)
            self.ants.append(ant)
            print(f"[configure_world] Combattante #{i} created at {ant.position}")

        print(f"[configure_world] World configured: ants={len(self.ants)}, walls={len(self.world.walls)}, foods={len(self.world.foods)}, traps={len(self.world.traps)}")

    def toggle_pause(self):
        with self.lock:
            self.paused = not self.paused
            print(f"[toggle_pause] paused -> {self.paused}")

    def set_speed(self, s):
        with self.lock:
            old = self.speed
            self.speed = max(0.1, min(s, 1000000))
            print(f"[set_speed] speed changed from {old} to {self.speed}")

    def reset(self):
        with self.lock:
            print("[reset] Resetting simulation state")
            self.running = False
            self.paused = True
            self.world = None
            self.ants.clear()
            self.pheromone = None
            self.q_table.clear()
            print("[reset] Reset complete")

    def get_state(self, ant):
        return ant.position.x, ant.position.y

    def choose_action(self, ant):
        state = self.get_state(ant)
        if state not in self.q_table:
            self.q_table[state] = [0.0 for _ in self.ACTIONS]
        epsilon = 0.1
        if np.random.rand() < epsilon:
            return np.random.randint(len(self.ACTIONS))  # exploration
        else:
            return int(np.argmax(self.q_table[state]))

    def update_q(self, state, action_idx, reward, next_state):
        if next_state not in self.q_table:
            self.q_table[next_state] = [0.0 for _ in self.ACTIONS]
        alpha = 0.5 #TODO: doit etre modulable
        gamma = 0.9 # idem
        best_next = max(self.q_table[next_state])
        self.q_table[state][action_idx] += alpha * (reward + gamma * best_next - self.q_table[state][action_idx])

    def step(self):
        if not self.world:
            return

        for ant in self.ants:
            ant.tick(1)

            if not ant.can_move():
                continue

            state = self.get_state(ant)
            action_idx = self.choose_action(ant)
            dx, dy = self.ACTIONS[action_idx]
            next_pos = Point(ant.position.x + dx, ant.position.y + dy).clamp(self.world.width, self.world.height)

            # calcul reward
            if self.world.is_food(next_pos):
                reward = Pheromone.REWARD_FOOD
            elif self.world.nest and (next_pos.x == self.world.nest.pos.x and next_pos.y == self.world.nest.pos.y):
                reward = Pheromone.REWARD_NEST
            elif self.world.is_trap(next_pos):
                reward = Pheromone.REWARD_TRAP
                next_pos = ant.position
            else:
                reward = Pheromone.REWARD_OTHER

            # update Q
            next_state = (next_pos.x, next_pos.y)
            self.update_q(state, action_idx, reward, next_state)

            ant.position = next_pos
            ant.start_move_cooldown()

        # diffusion phéromones
        self.world.decay_pheromones()

    def run(self):
        """Boucle moteur thread séparé"""
        print("[run] Engine thread starting")
        self.running = True
        while self.running:
            with self.lock:
                if not self.paused and self.world:
                    print("[run] stepping engine (not paused)")
                    self.step()
                else:
                    if self.paused:
                        print("[run] engine paused")
                    else:
                        print("[run] no world configured")
            sleep_time = 1.0 / max(0.1, self.speed)
            print(f"[run] sleeping for {sleep_time:.3f}s")
            time.sleep(sleep_time)
        print("[run] Engine thread exiting")
