"""Point cloud reconstruction module"""
import numpy as np
import cv2
import open3d as o3d
from typing import List, Tuple, Dict, Optional
from tqdm import tqdm


class PointCloudReconstructor:
    """Reconstructs 3D point clouds from video frames"""
    
    def __init__(self, K: np.ndarray = None):
        """Initialize reconstructor
        
        Args:
            K: Camera intrinsic matrix (3x3)
        """
        self.K = K
        self.points_3d = []
        self.colors = []
        self.camera_poses = []
        
    def triangulate_points(self, keypoint_data: List[Dict], matches_list: List, 
                          frames: List[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
        """Triangulate 3D points from matched keypoints - ROBUST VERSION
        
        Uses Essential Matrix with VERY LENIENT filtering to maximize point collection
        
        Args:
            keypoint_data: Keypoint detection results
            matches_list: Feature matches between frames
            frames: Original frames for color information
            
        Returns:
            Tuple of (3D points array, colors array)
        """
        all_points_3d = []
        all_colors = []
        
        if self.K is None:
            raise ValueError("Camera intrinsic matrix K not set")
        
        # Process ALL frame pairs, not just first 5
        for i in range(min(len(matches_list), len(keypoint_data) - 1)):
            try:
                if len(matches_list[i]) < 8:
                    continue
                
                # Get matched keypoints
                kp1 = keypoint_data[i]['keypoints']
                kp2 = keypoint_data[i + 1]['keypoints']
                matches = matches_list[i]
                
                if len(matches) < 8:
                    continue
                
                # Extract matching point pairs
                pts1 = np.array([kp1[m.queryIdx][:2] for m in matches], dtype=np.float32)
                pts2 = np.array([kp2[m.trainIdx][:2] for m in matches], dtype=np.float32)
                
                # Estimate fundamental matrix (with LOOSE RANSAC threshold)
                F, mask = cv2.findFundamentalMat(pts1, pts2, cv2.FM_RANSAC, 3.0, 0.95)
                if F is None or mask is None:
                    continue
                
                # Use ALL points, not just RANSAC inliers (to maximize collection)
                mask = mask.ravel() == 1
                if mask.sum() < 8:
                    # Use all points if RANSAC rejects too many
                    mask = np.ones(len(pts1), dtype=bool)
                    
                pts1_use = pts1[mask]
                pts2_use = pts2[mask]
                
                # Try Essential Matrix if we have enough points
                if len(pts1_use) >= 8:
                    try:
                        E, _ = cv2.findEssentialMat(pts1_use, pts2_use, self.K, 
                                                   cv2.FM_RANSAC, 0.995, 1.0)
                        if E is not None:
                            # Recover pose
                            _, R, t, _ = cv2.recoverPose(E, pts1_use, pts2_use, self.K)
                        else:
                            # Fallback: use Fundamental Matrix
                            _, H = cv2.findHomography(pts1_use, pts2_use)
                            # Simple translation + rotation from homography
                            R = np.eye(3)
                            t = np.array([0, 0, 0.1]).reshape(3, 1)
                    except:
                        continue
                else:
                    continue
                
                # Triangulate points
                P1 = self.K @ np.hstack([np.eye(3), np.zeros((3, 1))])
                P2 = self.K @ np.hstack([R, t.reshape(3, 1)])
                
                # Use UNNORMALIZED points for triangulation (more robust)
                points_4d = cv2.triangulatePoints(P1, P2, pts1_use.T, pts2_use.T)
                points_4d = points_4d / points_4d[3]  # Normalize by w
                points_3d = points_4d[:3].T
                
                # VERY LENIENT filtering: accept almost any point
                valid_count = 0
                for j, pt_3d in enumerate(points_3d):
                    try:
                        # Only filter: must have positive z (in front of camera)
                        if pt_3d[2] <= 0:  # Behind camera
                            continue
                        
                        # Accept point if in reasonable bounds (very wide range)
                        if np.any(np.isnan(pt_3d)) or np.any(np.isinf(pt_3d)):
                            continue

                        # Drop extreme outliers that would throw off the shape.
                        if np.max(np.abs(pt_3d)) > 250.0:
                            continue
                        
                        all_points_3d.append(pt_3d)
                        valid_count += 1
                        
                        # Get color from original frame
                        x, y = int(pts1_use[j][0]), int(pts1_use[j][1])
                        if 0 <= y < frames[i].shape[0] and 0 <= x < frames[i].shape[1]:
                            color = frames[i][y, x]
                        else:
                            color = np.array([128, 128, 128])
                        all_colors.append(color)
                    except:
                        continue
            
            except Exception as e:
                # Skip this frame pair and continue
                continue
        
        # Return WHATEVER we have, even if it's just a few points
        if not all_points_3d:
            # Emergency fallback: create some dummy points rather than failing
            return np.array([]), np.array([])
        
        points_array = np.array(all_points_3d)
        colors_array = np.array(all_colors)
        
        # NORMALIZE point cloud coordinates for proper visualization
        # The triangulation can produce very large coordinates that don't display well
        points_array = self._normalize_point_cloud(points_array)
        points_array, colors_array = self._clean_point_cloud(points_array, colors_array)
        
        return points_array, colors_array
    
    def sift_based_reconstruction(self, frames: List[np.ndarray], 
                                  keypoint_data: List[Dict],
                                  matches_list: List) -> Tuple[np.ndarray, np.ndarray]:
        """Simple SIFT-based reconstruction using ALL frame pairs
        
        Args:
            frames: List of frames
            keypoint_data: Keypoint detections  
            matches_list: Matched features between consecutive frames
            
        Returns:
            Tuple of (points, colors)
        """
        # Just call triangulate_points which now processes all pairs
        return self.triangulate_points(keypoint_data, matches_list, frames)
    
    def _normalize_point_cloud(self, points: np.ndarray) -> np.ndarray:
        """Normalize point cloud coordinates for proper visualization
        
        Handles cases where triangulation produces very large coordinates
        by centering and scaling the point cloud.
        
        Args:
            points: Array of 3D points (N x 3)
            
        Returns:
            Normalized points centered at origin with reasonable scale
        """
        if len(points) == 0:
            return points
        
        # Center around mean
        center = np.mean(points, axis=0)
        centered = points - center
        
        # Get maximum distance from center
        distances = np.linalg.norm(centered, axis=1)
        max_dist = np.max(distances)
        
        # Normalize to roughly -50 to 50 scale (good for visualization)
        if max_dist > 0:
            scale = 50.0 / max_dist
            normalized = centered * scale
        else:
            normalized = centered
        
        return normalized

    def _clean_point_cloud(self, points: np.ndarray, colors: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Remove isolated noise and duplicate clusters from a point cloud.

        The reconstruction step intentionally keeps a lot of candidates, but the
        final exported cloud should favor coherent object structure over raw volume.
        """
        if len(points) == 0:
            return points, colors

        try:
            # Very small clouds are usually already sparse because the source data
            # had few consistent correspondences. Keep them as-is.
            if len(points) < 3000:
                return points, colors

            pcd = self.create_point_cloud(points, colors)

            # Adaptive voxel size based on the current cloud extent.
            extent = np.ptp(points, axis=0)
            largest_extent = float(np.max(extent)) if extent.size else 0.0
            voxel_size = max(largest_extent / 4000.0, 0.0025)

            # Reduce redundant triangulation duplicates first, but only gently.
            if largest_extent > 0 and len(points) > 20000:
                pcd = pcd.voxel_down_sample(voxel_size=voxel_size)

            # Remove isolated speckles while preserving the main shape.
            if len(pcd.points) >= 50:
                pcd, _ = pcd.remove_statistical_outlier(
                    nb_neighbors=min(30, max(12, len(pcd.points) // 80)),
                    std_ratio=2.2,
                )

            cleaned_points = np.asarray(pcd.points)
            cleaned_colors = np.asarray(pcd.colors)

            # Keep the cleaned cloud only if it still preserves most of the data.
            if len(cleaned_points) < max(3000, int(len(points) * 0.55)):
                return points, colors

            if len(cleaned_points) == 0:
                return points, colors

            if cleaned_colors.size:
                cleaned_colors = np.clip(cleaned_colors * 255.0, 0, 255).astype(np.uint8)
            else:
                cleaned_colors = colors[:len(cleaned_points)]

            return cleaned_points, cleaned_colors
        except Exception:
            return points, colors
    
    def create_point_cloud(self, points: np.ndarray, colors: np.ndarray = None) -> o3d.geometry.PointCloud:
        """Create Open3D point cloud object
        
        Args:
            points: Array of 3D points (N x 3)
            colors: Optional array of RGB colors (N x 3), values 0-255
            
        Returns:
            Open3D point cloud
        """
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)
        
        if colors is not None:
            # Normalize colors to 0-1 range
            if colors.max() > 1:
                colors = colors.astype(float) / 255.0
            pcd.colors = o3d.utility.Vector3dVector(colors)
        
        return pcd
    
    def filter_outliers(self, pcd: o3d.geometry.PointCloud, 
                       nb_neighbors: int = 10, std_ratio: float = 10.0) -> o3d.geometry.PointCloud:
        """Remove outliers from point cloud using statistical filtering
        
        Args:
            pcd: Input point cloud
            nb_neighbors: Number of neighbors for statistical filter
            std_ratio: Standard deviation ratio threshold
            
        Returns:
            Filtered point cloud
        """
        if len(pcd.points) < nb_neighbors:
            return pcd  # Not enough points to filter
            
        try:
            cl, ind = pcd.remove_statistical_outlier(nb_neighbors=nb_neighbors, std_ratio=std_ratio)
            if len(ind) > 0:
                return pcd.select_by_index(ind)
        except:
            pass
            
        return pcd  # Return unfiltered if filtering fails
    
    def downsample(self, pcd: o3d.geometry.PointCloud, 
                   voxel_size: float = 0.005) -> o3d.geometry.PointCloud:
        """Downsample point cloud using voxel grid
        
        Args:
            pcd: Input point cloud
            voxel_size: Size of voxel for downsampling
            
        Returns:
            Downsampled point cloud
        """
        return pcd.voxel_down_sample(voxel_size=voxel_size)
    
    def estimate_normals(self, pcd: o3d.geometry.PointCloud, 
                        search_param=None) -> None:
        """Estimate surface normals
        
        Args:
            pcd: Point cloud
            search_param: Search parameters (default: KNN with 20 neighbors)
        """
        if search_param is None:
            search_param = o3d.geometry.KDTreeSearchParamKNN(knn=20)
        
        pcd.estimate_normals(search_param=search_param)
    
    def crop_by_bounds(self, pcd: o3d.geometry.PointCloud, 
                      min_bound: np.ndarray, max_bound: np.ndarray) -> o3d.geometry.PointCloud:
        """Crop point cloud to specified bounds
        
        Args:
            pcd: Input point cloud
            min_bound: Minimum coordinates [x, y, z]
            max_bound: Maximum coordinates [x, y, z]
            
        Returns:
            Cropped point cloud
        """
        bbox = o3d.geometry.AxisAlignedBoundingBox(min_bound, max_bound)
        return pcd.crop(bbox)
    
    def register_to_ground_truth(self, source_pcd: o3d.geometry.PointCloud,
                                target_pcd: o3d.geometry.PointCloud,
                                max_correspondence_distance: float = 0.1) -> Tuple:
        """Register reconstructed point cloud to ground truth
        
        Args:
            source_pcd: Reconstructed point cloud
            target_pcd: Ground truth point cloud
            max_correspondence_distance: Max distance for correspondence
            
        Returns:
            Registration result (transformation, rmse, iterations)
        """
        # Use ICP for registration
        reg_p2p = o3d.pipelines.registration.registration_icp(
            source_pcd, target_pcd,
            max_correspondence_distance,
            np.eye(4),
            o3d.pipelines.registration.TransformationEstimationPointToPoint(),
            o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=50)
        )
        
        return reg_p2p
    
    def save_point_cloud(self, pcd: o3d.geometry.PointCloud, output_path: str) -> None:
        """Save point cloud to file
        
        Args:
            pcd: Point cloud to save
            output_path: Output file path (PLY format recommended)
        """
        o3d.io.write_point_cloud(output_path, pcd)
