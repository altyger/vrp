# or_tools_solver.py
import numpy as np
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp
from logger import log_activity
from typing import List, Tuple, Optional

def solve_tsp_ortools(dist_matrix: np.ndarray) -> Optional[Tuple[List[int], float]]:
    """
    Menyelesaikan Traveling Salesperson Problem (TSP) menggunakan Google OR-Tools.
    Titik awal (depot) selalu diasumsikan berada di indeks 0.

    Args:
        dist_matrix (np.ndarray): Matriks jarak dalam kilometer.

    Returns:
        Optional[Tuple[List[int], float]]: 
        Tuple berisi (urutan indeks rute, total jarak rute dalam km).
        Mengembalikan None jika tidak ada solusi yang ditemukan.
    """
    num_locations = dist_matrix.shape[0]

    if num_locations < 2:
        return [], 0.0

    try:
        # Buat routing index manager dan model routing
        manager = pywrapcp.RoutingIndexManager(num_locations, 1, 0) # 1 kendaraan, depot di indeks 0
        routing = pywrapcp.RoutingModel(manager)

        # Buat callback untuk jarak
        def distance_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            # Kalikan dengan 1000 untuk mengubah km menjadi integer (meter) agar lebih presisi
            return int(dist_matrix[from_node][to_node] * 1000)

        transit_callback_index = routing.RegisterTransitCallback(distance_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

        # Atur parameter pencarian
        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
        search_parameters.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        search_parameters.time_limit.FromSeconds(30)

        # Selesaikan masalah
        solution = routing.SolveWithParameters(search_parameters)

        if solution:
            # Ekstrak rute dan jarak
            total_distance_km = solution.ObjectiveValue() / 1000.0
            route_indices = []
            index = routing.Start(0)
            while not routing.IsEnd(index):
                node_index = manager.IndexToNode(index)
                route_indices.append(node_index)
                index = solution.Value(routing.NextVar(index))
            
            # Tambahkan node terakhir untuk kembali ke depot
            route_indices.append(manager.IndexToNode(index))

            log_activity(f"OR-Tools menemukan solusi TSP dengan jarak {total_distance_km:.2f} km.")
            return route_indices, total_distance_km
        else:
            log_activity("OR-Tools tidak dapat menemukan solusi untuk TSP.")
            return None

    except Exception as e:
        log_activity(f"Error kritis di OR-Tools solver: {e}")
        return None

