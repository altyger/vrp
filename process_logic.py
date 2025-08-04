# process_logic.py
from PyQt5.QtCore import QObject, pyqtSignal, QCoreApplication
from logger import log_activity
from typing import Dict, Any, List, Tuple, Callable, Optional
import numpy as np
import hdbscan
import networkx as nx
from shapely.geometry import Point
from scipy.spatial import KDTree
from scipy.spatial.distance import pdist, squareform
import traceback
import os
import json # [BARU] Untuk menyimpan/memuat snapped_nodes

# [DIUBAH] Impor fungsi konversi baru dari graph_utils
from graph_utils import haversine_distance, get_route_coordinates, snap_point_to_graph_node, convert_nx_to_igraph
from ga_optimizer import run_ga_optimization
from or_tools_solver import solve_tsp_ortools

class ProcessWorker(QObject):
    """
    [DIROMBAK] Worker yang mendukung mode pemrosesan terpisah dan menggunakan iGraph (C++)
    untuk perhitungan matriks jarak super cepat.
    """
    progress_updated = pyqtSignal(int)
    progress_text_updated = pyqtSignal(str)
    processing_finished = pyqtSignal(dict, dict, dict)

    ANALYSIS_PROGRESS_WEIGHTS = {
        'ga_optimization': 40, 'hdbscan': 5, 'find_gateways': 10,
        'main_route': 20, 'branch_routes': 20, 'finalize': 5,
    }

    def __init__(self, tbbm_data: Dict[str, Any], spbu_data: Dict[str, Any], 
                 road_graph: Optional[nx.Graph], mode: str, force_recalc: bool = False):
        super().__init__()
        self.tbbm_data = tbbm_data
        self.spbu_data = spbu_data
        self.road_graph = road_graph
        self.mode = mode
        self.force_recalc = force_recalc
        self._is_interruption_requested = False

    def request_interruption(self):
        self._is_interruption_requested = True
        log_activity("Permintaan pembatalan diterima oleh worker.")

    def _safe_emit_finished(self, summary, clusters, routes):
        try:
            self.processing_finished.emit(summary, clusters, routes)
        except RuntimeError:
            log_activity("Gagal memancarkan sinyal selesai: Objek worker mungkin sudah dihapus.")

    def run(self):
        try:
            if self.mode == 'calculate_matrix':
                self.run_matrix_calculation()
            elif self.mode == 'run_analysis':
                self.run_analysis_from_cache()
            else:
                log_activity(f"Mode tidak dikenal: {self.mode}")
                self._safe_emit_finished({"success": False, "message": f"Mode tidak dikenal: {self.mode}"}, {}, {})
        except Exception as e:
            log_activity(f"ERROR kritis selama pemrosesan: {e}\n{traceback.format_exc()}")
            self._safe_emit_finished({"success": False, "message": "Terjadi error tak terduga."}, {}, {})

    def _get_cache_paths(self) -> Tuple[str, str]:
        """[DIUBAH] Mendapatkan path untuk DUA file cache: matriks dan node."""
        num_spbu = len(self.spbu_data)
        use_road_str = "road" if self.road_graph else "haversine"
        base_filename = f"dist_matrix_{num_spbu}_{use_road_str}"
        matrix_path = os.path.join("tmp", f"{base_filename}_matrix.npy")
        nodes_path = os.path.join("tmp", f"{base_filename}_nodes.json")
        return matrix_path, nodes_path

    def run_matrix_calculation(self):
        log_activity("Memulai mode: Perhitungan Matriks Jarak.")
        self.progress_text_updated.emit("Menghitung matriks jarak SPBU...")
        
        spbu_ids = list(self.spbu_data.keys())
        spbu_locations = {sid: (info['koordinat']['latitude'], info['koordinat']['longitude']) for sid, info in self.spbu_data.items()}
        
        result, _ = self._calculate_spbu_distance_matrix(
            spbu_locations, spbu_ids, self.progress_updated.emit, self.force_recalc
        )

        if self._is_interruption_requested:
            self._safe_emit_finished({"success": False, "message": "Dibatalkan"}, {}, {}); return
        
        if result is None:
            self._safe_emit_finished({"success": False, "message": "Gagal menghitung matriks"}, {}, {}); return
        
        self._safe_emit_finished({"success": True}, {}, {})

    def run_analysis_from_cache(self):
        log_activity("Memulai mode: Analisis dari Cache.")
        matrix_cache_path, nodes_cache_path = self._get_cache_paths()

        if not os.path.exists(matrix_cache_path) or not os.path.exists(nodes_cache_path):
            msg = "File cache matriks jarak atau node tidak ditemukan. Harap hitung matriks terlebih dahulu."
            self._safe_emit_finished({"success": False, "message": msg}, {}, {}); return
        
        try:
            distance_matrix = np.load(matrix_cache_path)
            with open(nodes_cache_path, 'r') as f:
                snapped_nodes_list = json.load(f)
                snapped_spbu_nodes = {k: tuple(v) for k, v in snapped_nodes_list.items()}
            log_activity("Matriks jarak dan node berhasil dimuat dari cache.")
        except Exception as e:
            self._safe_emit_finished({"success": False, "message": f"Gagal memuat cache: {e}"}, {}, {}); return
        
        current_progress_base = 0
        tbbm_id = list(self.tbbm_data.keys())[0]
        tbbm_info = self.tbbm_data[tbbm_id]
        spbu_ids = list(self.spbu_data.keys())
        
        stage_weight = self.ANALYSIS_PROGRESS_WEIGHTS['ga_optimization']
        self.progress_text_updated.emit("Tahap 1/6: Mengoptimalkan parameter kluster (GA)...")
        progress_callback = lambda p: self.progress_updated.emit(current_progress_base + int(p * stage_weight))
        optimal_min_cluster_size = run_ga_optimization(distance_matrix, len(spbu_ids), progress_callback)
        if self._is_interruption_requested: self._safe_emit_finished({}, {}, {}); return
        current_progress_base += stage_weight

        stage_weight = self.ANALYSIS_PROGRESS_WEIGHTS['hdbscan']
        self.progress_text_updated.emit(f"Tahap 2/6: Menjalankan HDBSCAN (min_size={int(optimal_min_cluster_size)})...")
        clusterer = hdbscan.HDBSCAN(min_cluster_size=int(optimal_min_cluster_size), metric='precomputed', allow_single_cluster=True)
        cluster_labels = clusterer.fit_predict(distance_matrix)
        cluster_assignments = {spbu_id: int(label) for spbu_id, label in zip(spbu_ids, cluster_labels)}
        clusters = {label: [] for label in np.unique(cluster_labels)}
        for spbu_id, label in cluster_assignments.items(): clusters[label].append(spbu_id)
        current_progress_base += stage_weight

        stage_weight = self.ANALYSIS_PROGRESS_WEIGHTS['find_gateways']
        self.progress_text_updated.emit("Tahap 3/6: Menentukan SPBU Gerbang...")
        tbbm_node = self._get_tbbm_node(tbbm_info)
        progress_callback = lambda p: self.progress_updated.emit(current_progress_base + int(p * stage_weight))
        gateway_spbus = self._find_gateway_spbus(clusters, tbbm_node, snapped_spbu_nodes, progress_callback)
        if self._is_interruption_requested: self._safe_emit_finished({}, {}, {}); return
        current_progress_base += stage_weight
        
        stage_weight = self.ANALYSIS_PROGRESS_WEIGHTS['main_route']
        self.progress_text_updated.emit("Tahap 4/6: Menghitung Rute Utama (TBBM -> Gerbang)...")
        main_route_nodes, main_route_dist = self._solve_main_route(tbbm_node, gateway_spbus, snapped_spbu_nodes)
        if self._is_interruption_requested: self._safe_emit_finished({}, {}, {}); return
        current_progress_base += stage_weight

        stage_weight = self.ANALYSIS_PROGRESS_WEIGHTS['branch_routes']
        self.progress_text_updated.emit("Tahap 5/6: Menghitung Rute Cabang per kluster...")
        progress_callback = lambda p: self.progress_updated.emit(current_progress_base + int(p * stage_weight))
        branch_routes, total_branch_dist = self._solve_branch_routes(clusters, gateway_spbus, snapped_spbu_nodes, progress_callback)
        if self._is_interruption_requested: self._safe_emit_finished({}, {}, {}); return
        current_progress_base += stage_weight
        
        self.progress_text_updated.emit("Tahap 6/6: Menyelesaikan dan menggabungkan hasil...")
        final_routes = {
            'main_route': self._get_route_coords_from_nodes(main_route_nodes),
            'branch_routes': [self._get_route_coords_from_nodes(path) for path in branch_routes]
        }
        final_results = {
            "success": True, "Analisis untuk TBBM": tbbm_info['nama'],
            "Metode Jarak": "Jaringan Jalan (iGraph C++)" if self.road_graph else "Garis Lurus (Haversine)",
            "Optimal min_cluster_size": optimal_min_cluster_size,
            "Jumlah Kluster Ditemukan": len(clusters) - (1 if -1 in clusters else 0),
            "Jumlah SPBU Noise": len(clusters.get(-1, [])),
            "Total Jarak Rute Utama (km)": f"{main_route_dist:.2f}",
            "Total Jarak Rute Cabang (km)": f"{total_branch_dist:.2f}",
            "Total Jarak Keseluruhan (km)": f"{main_route_dist + total_branch_dist:.2f}"
        }
        self.progress_updated.emit(100)
        self._safe_emit_finished(final_results, cluster_assignments, final_routes)

    def _calculate_spbu_distance_matrix(self, locations, location_ids, progress_callback: Callable[[int], None], force_recalc: bool):
        matrix_cache_path, nodes_cache_path = self._get_cache_paths()

        if not force_recalc and os.path.exists(matrix_cache_path) and os.path.exists(nodes_cache_path):
            log_activity("Memuat matriks jarak dan node dari cache.")
            try:
                dist_matrix = np.load(matrix_cache_path)
                with open(nodes_cache_path, 'r') as f:
                    snapped_nodes = {k: tuple(v) for k, v in json.load(f).items()}
                progress_callback(100)
                return dist_matrix, snapped_nodes
            except Exception as e:
                log_activity(f"Gagal memuat cache: {e}. Menghitung ulang.")

        log_activity("Memulai perhitungan matriks jarak.")
        snapped_nodes = {}
        use_road_network = self.road_graph and self.road_graph.number_of_nodes() > 0

        if use_road_network:
            try:
                graph_nodes_list = list(self.road_graph.nodes())
                kdtree = KDTree(graph_nodes_list)
                for i, loc_id in enumerate(location_ids):
                    lat, lon = locations[loc_id]
                    _, index = kdtree.query([lon, lat])
                    snapped_nodes[loc_id] = tuple(kdtree.data[index])
                    progress_callback(int(10 * (i + 1) / len(location_ids)))
                    if self._is_interruption_requested: return None, None

                log_activity("Menggunakan iGraph (backend C++) untuk perhitungan matriks jarak.")
                ig_graph, nx_to_ig_map = convert_nx_to_igraph(self.road_graph)
                snapped_ig_ids = [nx_to_ig_map[snapped_nodes[loc_id]] for loc_id in location_ids]

                self.progress_text_updated.emit("Menjalankan perhitungan jarak (iGraph C++)...")
                QCoreApplication.processEvents()
                
                dist_matrix_list = ig_graph.shortest_paths(source=snapped_ig_ids, target=snapped_ig_ids, weights='weight')
                dist_matrix = np.array(dist_matrix_list)
                
                progress_callback(95)

                np.save(matrix_cache_path, dist_matrix)
                with open(nodes_cache_path, 'w') as f:
                    json.dump(snapped_nodes, f)
                log_activity(f"Matriks jarak dan node disimpan ke cache.")
                progress_callback(100)
                return dist_matrix, snapped_nodes
            except Exception as e:
                log_activity(f"Error kalkulasi matriks jarak: {e}\n{traceback.format_exc()}"); return None, None
        else:
            coords = np.array([locations[loc_id] for loc_id in location_ids])
            dist_matrix = squareform(pdist(np.radians(coords), metric='haversine')) * 6371
            np.save(matrix_cache_path, dist_matrix)
            haversine_nodes = {lid: (locs[1], locs[0]) for lid, locs in locations.items()}
            with open(nodes_cache_path, 'w') as f:
                json.dump(haversine_nodes, f)
            progress_callback(100)
            return dist_matrix, haversine_nodes

    def _get_tbbm_node(self, tbbm_info):
        if self.road_graph:
            lat, lon = tbbm_info["koordinat"]["latitude"], tbbm_info["koordinat"]["longitude"]
            return snap_point_to_graph_node(self.road_graph, Point(lon, lat))
        return (tbbm_info["koordinat"]["longitude"], tbbm_info["koordinat"]["latitude"])

    def _get_distance(self, node1, node2):
        if self.road_graph:
            try:
                return nx.shortest_path_length(self.road_graph, source=node1, target=node2, weight='weight')
            except (nx.NetworkXNoPath, nx.NodeNotFound): return 99999
        return haversine_distance(node1[1], node1[0], node2[1], node2[0])

    def _find_gateway_spbus(self, clusters, tbbm_node, snapped_spbu_nodes, progress_callback: Callable[[float], None]):
        gateway_spbus = {}
        cluster_items = [item for item in clusters.items() if item[0] != -1]
        total_clusters = len(cluster_items)
        if total_clusters == 0:
            progress_callback(1.0); return {}
        
        for i, (label, spbu_ids) in enumerate(cluster_items):
            min_dist, gateway_id = float('inf'), None
            for spbu_id in spbu_ids:
                spbu_node = snapped_spbu_nodes.get(spbu_id)
                if spbu_node and (dist := self._get_distance(tbbm_node, spbu_node)) < min_dist:
                    min_dist, gateway_id = dist, spbu_id
            if gateway_id: gateway_spbus[label] = gateway_id
            progress_callback((i + 1) / total_clusters)
        return gateway_spbus

    def _solve_main_route(self, tbbm_node, gateway_spbus, snapped_spbu_nodes):
        if not gateway_spbus: return [tbbm_node, tbbm_node], 0.0
        gateway_ids = list(gateway_spbus.values())
        nodes_to_route = [tbbm_node] + [snapped_spbu_nodes.get(gid) for gid in gateway_ids]
        dist_matrix = self._create_dist_matrix_for_nodes(nodes_to_route)
        solution = solve_tsp_ortools(dist_matrix)
        if solution:
            route_indices, total_dist = solution
            return [nodes_to_route[i] for i in route_indices], total_dist
        return [tbbm_node, tbbm_node], 0.0

    def _solve_branch_routes(self, clusters, gateway_spbus, snapped_spbu_nodes, progress_callback: Callable[[float], None]):
        all_branch_routes, total_dist = [], 0
        gateway_items = list(gateway_spbus.items())
        total_gateways = len(gateway_items)
        if total_gateways == 0:
            progress_callback(1.0); return [], 0.0

        for i, (label, gateway_id) in enumerate(gateway_items):
            cluster_spbu_ids = clusters[label]
            if len(cluster_spbu_ids) <= 1: continue
            gateway_node = snapped_spbu_nodes.get(gateway_id)
            other_spbu_ids = [sid for sid in cluster_spbu_ids if sid != gateway_id]
            if not other_spbu_ids: continue
            nodes_to_route = [gateway_node] + [snapped_spbu_nodes.get(sid) for sid in other_spbu_ids]
            dist_matrix = self._create_dist_matrix_for_nodes(nodes_to_route)
            solution = solve_tsp_ortools(dist_matrix)
            if solution:
                route_indices, branch_dist = solution
                all_branch_routes.append([nodes_to_route[i] for i in route_indices])
                total_dist += branch_dist
            progress_callback((i + 1) / total_gateways)
        return all_branch_routes, total_dist

    def _create_dist_matrix_for_nodes(self, nodes):
        num_nodes = len(nodes)
        dist_matrix = np.zeros((num_nodes, num_nodes))
        for i in range(num_nodes):
            for j in range(i, num_nodes):
                dist = self._get_distance(nodes[i], nodes[j])
                dist_matrix[i, j] = dist_matrix[j, i] = dist
        return dist_matrix
    
    def _get_route_coords_from_nodes(self, node_path):
        if not node_path or len(node_path) < 2: return [[lat, lon] for lon, lat in node_path]
        if not self.road_graph: return [[lat, lon] for lon, lat in node_path]
        full_route_coords = []
        for i in range(len(node_path) - 1):
            start_node, end_node = node_path[i], node_path[i+1]
            if start_node == end_node: continue
            segment_coords, _ = get_route_coordinates(self.road_graph, start_node, end_node)
            if segment_coords:
                full_route_coords.extend(segment_coords[:-1])
        if node_path:
            last_node = node_path[-1]
            full_route_coords.append([last_node[1], last_node[0]])
        return full_route_coords
