# ga_optimizer.py
import random
import numpy as np
import hdbscan
from deap import base, creator, tools, algorithms
from logger import log_activity
from typing import Callable, Optional

def evaluate_clustering(individual, distance_matrix, data_points_count):
    min_cluster_size = max(2, int(individual[0]))
    try:
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=min_cluster_size,
            metric='precomputed',
            allow_single_cluster=True
        ).fit(distance_matrix)
        noise_count = np.count_nonzero(clusterer.labels_ == -1)
        clustered_ratio = (data_points_count - noise_count) / data_points_count
        validity_score = clusterer.relative_validity_
        fitness = (clustered_ratio * 0.4) + (validity_score * 0.6)
        return (fitness,)
    except Exception:
        return (0.0,)

def run_ga_optimization(distance_matrix, data_points_count, progress_callback: Optional[Callable[[float], None]] = None):
    """
    [DIUBAH] Menjalankan Algoritma Genetika dan melaporkan kemajuan per generasi.
    """
    log_activity("Memulai optimasi Algoritma Genetika untuk min_cluster_size.")
    
    def cxSwap(ind1, ind2):
        ind1[0], ind2[0] = ind2[0], ind1[0]
        return ind1, ind2

    if not hasattr(creator, "FitnessMax"):
        creator.create("FitnessMax", base.Fitness, weights=(1.0,))
    if not hasattr(creator, "Individual"):
        creator.create("Individual", list, fitness=creator.FitnessMax)

    toolbox = base.Toolbox()
    max_possible_size = max(5, data_points_count // 4)
    toolbox.register("attr_int", random.randint, 2, max_possible_size)
    toolbox.register("individual", tools.initRepeat, creator.Individual, toolbox.attr_int, n=1)
    toolbox.register("population", tools.initRepeat, list, toolbox.individual)
    toolbox.register("evaluate", evaluate_clustering, distance_matrix=distance_matrix, data_points_count=data_points_count)
    toolbox.register("mate", cxSwap)
    toolbox.register("mutate", tools.mutUniformInt, low=2, up=max_possible_size, indpb=0.2)
    toolbox.register("select", tools.selTournament, tournsize=3)

    population = toolbox.population(n=20)
    hof = tools.HallOfFame(1)
    stats = tools.Statistics(lambda ind: ind.fitness.values)
    stats.register("avg", np.mean)
    stats.register("max", np.max)

    # [DIUBAH] Menggunakan loop manual untuk melaporkan progress
    ngen = 15
    for gen in range(ngen):
        offspring = algorithms.varAnd(population, toolbox, cxpb=0.5, mutpb=0.2)
        fits = toolbox.map(toolbox.evaluate, offspring)
        for fit, ind in zip(fits, offspring):
            ind.fitness.values = fit
        population = toolbox.select(offspring, k=len(population))
        hof.update(population)
        record = stats.compile(population)
        log_activity(f"GA Gen {gen+1}: Max Fitness = {record['max']:.3f}")
        
        if progress_callback:
            progress_callback((gen + 1) / ngen)

    if not hof: # Jika tidak ada solusi yang ditemukan
        log_activity("GA tidak menemukan solusi. Mengembalikan nilai default 5.")
        return 5
        
    best_individual_value = hof[0][0]
    log_activity(f"Optimasi GA selesai. min_cluster_size terbaik ditemukan: {best_individual_value}")
    
    return int(best_individual_value)
