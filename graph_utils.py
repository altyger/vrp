# graph_utils.py
import networkx as nx
from shapely.geometry import Point, LineString, MultiPoint, shape, MultiLineString
from shapely.ops import nearest_points
import math
from logger import log_activity
from PyQt5.QtCore import QCoreApplication
from typing import Tuple, List, Optional, Dict, Any
import igraph as ig # [BARU] Impor pustaka igraph

# --- Constants ---
EARTH_RADIUS_KM = 6371

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Menghitung jarak antara dua titik di Bumi menggunakan rumus Haversine.
    """
    lat1_rad, lon1_rad, lat2_rad, lon2_rad = map(math.radians, [lat1, lon1, lat2, lon2])

    dlon = lon2_rad - lon1_rad
    dlat = lat2_rad - lat1_rad

    a = math.sin(dlat / 2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_KM * c

def build_road_graph(geojson_data: Dict[str, Any], progress_dialog=None, qapp: Optional[QCoreApplication] = None) -> nx.Graph:
    """
    Membangun objek networkx.Graph dari data jalan GeoJSON.
    """
    graph = nx.Graph()
    log_activity("Memulai pembangunan graf jalan dari data GeoJSON.")
    
    if not isinstance(geojson_data, dict) or "features" not in geojson_data:
        log_activity("Error: Data GeoJSON tidak valid atau tidak memiliki kunci 'features'.")
        return graph

    features = geojson_data["features"]
    total_features = len(features)

    for i, feature in enumerate(features):
        if progress_dialog and progress_dialog.wasCanceled():
            log_activity("Pembangunan graf dibatalkan oleh pengguna.")
            return nx.Graph()

        geometry = feature.get("geometry")
        if not geometry:
            continue

        geometries_to_process = []
        geom_type = geometry.get("type")
        if geom_type == "LineString":
            geometries_to_process.append(shape(geometry))
        elif geom_type == "MultiLineString":
            geometries_to_process.extend([LineString(ls_coords) for ls_coords in geometry.get("coordinates", [])])
        
        for line_string in geometries_to_process:
            if line_string.is_empty:
                continue
            
            coords = list(line_string.coords)
            for j in range(len(coords) - 1):
                start_coord = coords[j]
                end_coord = coords[j+1]
                
                node1 = (start_coord[0], start_coord[1])
                node2 = (end_coord[0], end_coord[1])

                graph.add_node(node1, pos=node1)
                graph.add_node(node2, pos=node2)

                dist = haversine_distance(node1[1], node1[0], node2[1], node2[0])
                
                if not graph.has_edge(node1, node2) or dist < graph[node1][node2]['weight']:
                    graph.add_edge(node1, node2, weight=dist)
        
        if progress_dialog and qapp:
            progress_value = int((i + 1) / total_features * 100)
            progress_dialog.setValue(progress_value)
            progress_dialog.setLabelText(f"Membangun graf: Memproses fitur {i+1}/{total_features}...")
            qapp.processEvents()

    log_activity(f"Pembangunan graf selesai. Total node: {graph.number_of_nodes()}, Total edge: {graph.number_of_edges()}.")
    return graph

def convert_nx_to_igraph(nx_graph: nx.Graph) -> Tuple[ig.Graph, Dict[Tuple[float, float], int]]:
    """
    [BARU] Mengonversi graf NetworkX menjadi graf iGraph untuk perhitungan performa tinggi.
    
    Returns:
        Tuple[ig.Graph, Dict]: Tuple berisi graf iGraph dan pemetaan dari koordinat node NetworkX ke ID integer iGraph.
    """
    log_activity("Memulai konversi graf dari NetworkX ke iGraph.")
    # iGraph menggunakan indeks integer untuk node, jadi kita perlu pemetaan.
    node_map = {node: i for i, node in enumerate(nx_graph.nodes())}
    
    ig_graph = ig.Graph(n=len(node_map), directed=False)
    
    edges = [(node_map[u], node_map[v]) for u, v in nx_graph.edges()]
    ig_graph.add_edges(edges)
    
    weights = [data['weight'] for u, v, data in nx_graph.edges(data=True)]
    ig_graph.es['weight'] = weights
    
    # Simpan koordinat node asli sebagai atribut di graf iGraph
    ig_graph.vs['nx_node'] = list(nx_graph.nodes())
    
    log_activity(f"Konversi ke iGraph selesai. Total node: {ig_graph.vcount()}, Total edge: {ig_graph.ecount()}.")
    return ig_graph, node_map

def snap_point_to_graph_node(graph: nx.Graph, point_shapely: Point) -> Optional[Tuple[float, float]]:
    """
    Menemukan node terdekat di graf ke titik Shapely yang diberikan.
    """
    if not graph or graph.number_of_nodes() == 0:
        log_activity("Graf kosong, tidak dapat menemukan node terdekat.")
        return None

    nodes = list(graph.nodes)
    graph_points = MultiPoint([Point(lon, lat) for lon, lat in nodes])
    
    try:
        _, nearest_geom_on_graph = nearest_points(point_shapely, graph_points)
        nearest_node_coords = (nearest_geom_on_graph.x, nearest_geom_on_graph.y)
        
        if graph.has_node(nearest_node_coords):
            log_activity(f"Titik ({point_shapely.y:.4f}, {point_shapely.x:.4f}) di-snap ke node: ({nearest_node_coords[1]:.4f}, {nearest_node_coords[0]:.4f}).")
            return nearest_node_coords
        else:
            min_dist = float('inf')
            closest_node = None
            for node in nodes:
                dist = point_shapely.distance(Point(node))
                if dist < min_dist:
                    min_dist = dist
                    closest_node = node
            log_activity(f"Titik di-snap ke node terdekat (fallback): {closest_node}")
            return closest_node

    except Exception as e:
        log_activity(f"Error saat snapping titik ke node: {e}")
        return None

def get_route_coordinates(graph: nx.Graph, start_node: Tuple[float, float], end_node: Tuple[float, float]) -> Tuple[List[List[float]], float]:
    """
    Menghitung rute terpendek antara dua node menggunakan algoritma Dijkstra.
    """
    try:
        path_nodes = nx.shortest_path(graph, source=start_node, target=end_node, weight='weight')
        route_coords = [[lat, lon] for lon, lat in path_nodes]
        total_length = nx.shortest_path_length(graph, source=start_node, target=end_node, weight='weight')
        log_activity(f"Rute ditemukan dengan {len(path_nodes)} node dan total panjang: {total_length:.2f} km.")
        return route_coords, total_length

    except nx.NetworkXNoPath:
        log_activity(f"Tidak ada jalur ditemukan di graf antara {start_node} dan {end_node}.")
        return [], 0.0
    except Exception as e:
        log_activity(f"Error selama perhitungan rute: {e}")
        return [], 0.0
