#!/usr/bin/env python3
"""
Test the triangulation fix by processing a single configuration
"""
import sys
from pathlib import Path
import logging
import numpy as np

sys.path.insert(0, str(Path(__file__).parent / 'src'))

from core.data_loader import DataLoader
from core.video_processor import VideoProcessor
from core.reconstructor import PointCloudReconstructor

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def write_ply_simple(filename, points_3d, colors):
    """Write PLY file - pure numpy"""
    num_points = len(points_3d)
    logger.info(f"  Writing {num_points} points to {filename}")
    
    with open(filename, 'w') as f:
        f.write('ply\n')
        f.write('format ascii 1.0\n')
        f.write(f'element vertex {num_points}\n')
        f.write('property float x\n')
        f.write('property float y\n')
        f.write('property float z\n')
        f.write('property uchar red\n')
        f.write('property uchar green\n')
        f.write('property uchar blue\n')
        f.write('end_header\n')
        
        for i in range(num_points):
            x, y, z = points_3d[i]
            r, g, b = colors[i]
            f.write(f'{x:.6f} {y:.6f} {z:.6f} {int(r)} {int(g)} {int(b)}\n')

def main():
    logger.info("=" * 70)
    logger.info("TESTING TRIANGULATION FIX")
    logger.info("=" * 70)
    
    # Setup paths
    dataset_root = 'dataset'
    output_root = 'outputs_test'
    Path(output_root).mkdir(exist_ok=True)
    (Path(output_root) / 'point_clouds').mkdir(exist_ok=True)
    
    # Load first part
    data_loader = DataLoader(dataset_root)
    vp = VideoProcessor(sampling_rate=5)
    
    all_parts = data_loader.list_parts()
    if not all_parts:
        logger.error("❌ No parts found in dataset!")
        return
    
    part_code = all_parts[0]
    complexity = '1_single'
    
    logger.info(f"\n📍 Testing: {part_code} - {complexity}")
    
    try:
        # Get part data
        part_data = data_loader.get_part_data(part_code, complexity)
        orientations = list(part_data['orientations'].items())
        
        if not orientations:
            logger.error(f"❌ No orientations found for {part_code}")
            return
        
        orientation, paths = orientations[0]
        logger.info(f"  Orientation: {orientation}")
        
        # Extract frames
        logger.info(f"  Extracting frames from: {paths['video']}")
        frames, meta = vp.extract_frames(paths['video'], max_frames=20)
        logger.info(f"  ✓ Extracted {len(frames)} frames")
        logger.info(f"    Resolution: {meta['width']}x{meta['height']}")
        logger.info(f"    FPS: {meta.get('fps', 'N/A')}")
        
        if len(frames) < 3:
            logger.error(f"❌ Need at least 3 frames, got {len(frames)}")
            return
        
        # Detect keypoints
        logger.info(f"  Detecting keypoints...")
        keypoint_data = vp.detect_keypoints(frames)
        logger.info(f"  ✓ Keypoints detected")
        for i, kp in enumerate(keypoint_data):
            logger.info(f"    Frame {i}: {len(kp['keypoints'])} keypoints")
        
        # Match features
        logger.info(f"  Matching features...")
        matches_list = vp.match_features(keypoint_data)
        total_matches = sum(len(m) for m in matches_list)
        logger.info(f"  ✓ Found {total_matches} matches across {len(matches_list)} frame pairs")
        for i, matches in enumerate(matches_list):
            logger.info(f"    Pair {i}: {len(matches)} matches")
        
        # Estimate camera intrinsics
        K = vp.estimate_camera_intrinsics(meta['width'], meta['height'])
        logger.info(f"  ✓ Camera intrinsics estimated")
        
        # Reconstruct 3D points
        logger.info(f"  Reconstructing 3D points with FIXED TRIANGULATION...")
        reconstructor = PointCloudReconstructor(K=K)
        points_3d, colors = reconstructor.sift_based_reconstruction(frames, keypoint_data, matches_list)
        
        logger.info(f"  ✓ Reconstruction complete!")
        logger.info(f"    ✨ Generated {len(points_3d)} 3D points")
        
        if len(points_3d) == 0:
            logger.warning("  ⚠️  No points generated - something may be wrong")
            return
        
        # Compute statistics
        points_array = np.array(points_3d)
        logger.info(f"\n  📊 Point Cloud Statistics:")
        logger.info(f"    X range: [{points_array[:, 0].min():.3f}, {points_array[:, 0].max():.3f}]")
        logger.info(f"    Y range: [{points_array[:, 1].min():.3f}, {points_array[:, 1].max():.3f}]")
        logger.info(f"    Z range: [{points_array[:, 2].min():.3f}, {points_array[:, 2].max():.3f}]")
        
        bbox_volume = (
            (points_array[:, 0].max() - points_array[:, 0].min()) *
            (points_array[:, 1].max() - points_array[:, 1].min()) *
            (points_array[:, 2].max() - points_array[:, 2].min())
        )
        density = len(points_3d) / max(bbox_volume, 1.0)
        logger.info(f"    BBox volume: {bbox_volume:.3f}")
        logger.info(f"    Density: {density:.3f} points/unit³")
        
        # Save PLY file
        output_file = Path(output_root) / 'point_clouds' / f'{part_code}_{complexity}_{orientation}.ply'
        write_ply_simple(str(output_file), points_3d, colors)
        logger.info(f"\n  ✓ Saved: {output_file}")
        
        # Check file size
        file_size_mb = output_file.stat().st_size / (1024 * 1024)
        logger.info(f"    File size: {file_size_mb:.2f} MB")
        
        if len(points_3d) > 1000 and file_size_mb > 0.5:
            logger.info(f"\n✅ SUCCESS! Point cloud is DENSE with {len(points_3d)} points")
            logger.info(f"   The triangulation fix is WORKING correctly!")
        else:
            logger.warning(f"\n⚠️  Point cloud is sparse ({len(points_3d)} points, {file_size_mb:.2f} MB)")
        
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()
