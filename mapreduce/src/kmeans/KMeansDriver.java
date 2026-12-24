package kmeans;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.conf.Configured;
import org.apache.hadoop.fs.FSDataInputStream;
import org.apache.hadoop.fs.FSDataOutputStream;
import org.apache.hadoop.fs.FileStatus;
import org.apache.hadoop.fs.FileSystem;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.IntWritable;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.Reducer;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.input.TextInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;
import org.apache.hadoop.mapreduce.lib.output.TextOutputFormat;
import org.apache.hadoop.util.Tool;
import org.apache.hadoop.util.ToolRunner;

public class KMeansDriver extends Configured implements Tool {

    private static final long RANDOM_SEED = 42L;

    public static class AssignMapper extends Mapper<LongWritable, Text, LongWritable, Text> {
        private final List<KMeansMapper.Centroid> centroids = new ArrayList<>();
        private final Text outVal = new Text();

        @Override
        protected void setup(Context context) throws IOException {
            Configuration conf = context.getConfiguration();
            String centroidsPath = conf.get("kmeans.centroids.path");
            centroids.clear();
            centroids.addAll(KMeansMapper.loadCentroidsFromHdfs(conf, centroidsPath));
        }

        @Override
        protected void map(LongWritable key, Text value, Context context)
                throws IOException, InterruptedException {
            String line = value.toString().trim();
            if (line.isEmpty()) {
                return;
            }
            double[] point = KMeansMapper.parseVector(line);

            int bestClusterId = centroids.get(0).id;
            double minDistSq = KMeansMapper.squaredDistance(point, centroids.get(0).coords);
            for (int i = 1; i < centroids.size(); i++) {
                KMeansMapper.Centroid c = centroids.get(i);
                double distSq = KMeansMapper.squaredDistance(point, c.coords);
                if (distSq < minDistSq) {
                    minDistSq = distSq;
                    bestClusterId = c.id;
                }
            }

            double dist = Math.sqrt(minDistSq);
            outVal.set(bestClusterId + "\t" + String.format(Locale.US, "%.6f", dist) + "\t" + line);
            context.write(key, outVal);
        }
    }

    public static class AssignReducer extends Reducer<LongWritable, Text, IntWritable, Text> {
        private int lineIndex = 0;
        private final IntWritable outKey = new IntWritable();

        @Override
        protected void reduce(LongWritable key, Iterable<Text> values, Context context)
                throws IOException, InterruptedException {
            for (Text val : values) {
                outKey.set(lineIndex++);
                context.write(outKey, val);
            }
        }
    }

    private static List<double[]> readPointsFromHdfs(FileSystem fs, Path inputPath) throws IOException {
        List<double[]> points = new ArrayList<>();
        try (FSDataInputStream in = fs.open(inputPath);
             BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                points.add(KMeansMapper.parseVector(line));
            }
        }
        return points;
    }

    private static List<double[]> initKMeansPlusPlus(List<double[]> points, int k, long seed) {
        if (points.size() < k) {
            throw new IllegalArgumentException(
                    "Number of points (" + points.size() + ") is less than K (" + k + ")");
        }

        Random rand = new Random(seed);
        List<double[]> centroids = new ArrayList<>(k);

        int firstIdx = rand.nextInt(points.size());
        centroids.add(Arrays.copyOf(points.get(firstIdx), points.get(firstIdx).length));

        double[] minDistSq = new double[points.size()];
        for (int c = 1; c < k; c++) {
            double totalDistSq = 0.0;
            for (int i = 0; i < points.size(); i++) {
                double[] p = points.get(i);
                double best = KMeansMapper.squaredDistance(p, centroids.get(0));
                for (int j = 1; j < centroids.size(); j++) {
                    double d = KMeansMapper.squaredDistance(p, centroids.get(j));
                    if (d < best) {
                        best = d;
                    }
                }
                minDistSq[i] = best;
                totalDistSq += best;
            }

            if (totalDistSq == 0.0) {
                int fallbackIdx = rand.nextInt(points.size());
                centroids.add(Arrays.copyOf(points.get(fallbackIdx), points.get(fallbackIdx).length));
                continue;
            }

            double target = rand.nextDouble() * totalDistSq;
            double cumulative = 0.0;
            int chosenIdx = points.size() - 1;
            for (int i = 0; i < points.size(); i++) {
                cumulative += minDistSq[i];
                if (cumulative >= target) {
                    chosenIdx = i;
                    break;
                }
            }
            centroids.add(Arrays.copyOf(points.get(chosenIdx), points.get(chosenIdx).length));
        }

        return centroids;
    }

    private static void writeCentroids(FileSystem fs, Path path, List<double[]> centroids, long[] counts)
            throws IOException {
        try (FSDataOutputStream out = fs.create(path, true);
             BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(out, StandardCharsets.UTF_8))) {
            for (int i = 0; i < centroids.size(); i++) {
                double[] c = centroids.get(i);
                StringBuilder sb = new StringBuilder();
                sb.append(i).append('\t');
                for (int d = 0; d < c.length; d++) {
                    if (d > 0) {
                        sb.append(',');
                    }
                    sb.append(String.format(Locale.US, "%.6f", c[d]));
                }
                if (counts != null) {
                    sb.append('\t').append(counts[i]);
                }
                writer.write(sb.toString());
                writer.write('\n');
            }
        }
    }

    private static void writeHistory(FileSystem fs, Path path, List<String> rows) throws IOException {
        try (FSDataOutputStream out = fs.create(path, true);
             BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(out, StandardCharsets.UTF_8))) {
            writer.write("iteration,sse,max_shift\n");
            for (String row : rows) {
                writer.write(row);
                writer.write('\n');
            }
        }
    }

    private static Map<Integer, double[]> readReducerCentroids(
            FileSystem fs, Path outputDir, long[] countsOut) throws IOException {
        Map<Integer, double[]> updated = new HashMap<>();
        FileStatus[] statuses = fs.listStatus(outputDir);
        for (FileStatus status : statuses) {
            String name = status.getPath().getName();
            if (!name.startsWith("part-r-")) {
                continue;
            }
            try (FSDataInputStream in = fs.open(status.getPath());
                 BufferedReader reader = new BufferedReader(
                         new InputStreamReader(in, StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    line = line.trim();
                    if (line.isEmpty()) {
                        continue;
                    }
                    String[] parts = line.split("\t");
                    if (parts.length < 2) {
                        continue;
                    }
                    int clusterId = Integer.parseInt(parts[0].trim());
                    double[] coords = KMeansMapper.parseVector(parts[1].trim());
                    updated.put(clusterId, coords);
                    if (countsOut != null && parts.length >= 3 && clusterId >= 0 && clusterId < countsOut.length) {
                        countsOut[clusterId] = Long.parseLong(parts[2].trim());
                    }
                }
            }
        }
        return updated;
    }

    private static String formatVector(double[] vec) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < vec.length; i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(String.format(Locale.US, "%.6f", vec[i]));
        }
        return sb.toString();
    }

    @Override
    public int run(String[] args) throws Exception {
        String inputPathStr = args.length >= 1 ? args[0] : "/phone-input/phones_normalized.txt";
        String outputBaseStr = args.length >= 2 ? args[1] : "/phone-kmeans";
        int k = args.length >= 3 ? Integer.parseInt(args[2]) : 4;
        int maxIterations = args.length >= 4 ? Integer.parseInt(args[3]) : 20;
        double epsilon = args.length >= 5 ? Double.parseDouble(args[4]) : 0.0001;

        Configuration baseConf = getConf();
        String framework = baseConf.get("mapreduce.framework.name", "local");

        System.out.println("========================================================================");
        System.out.println("HADOOP MAPREDUCE K-MEANS CLUSTERING (JAVA 11)");
        System.out.println("========================================================================");
        System.out.println("Framework      : " + framework);
        System.out.println("Input HDFS     : " + inputPathStr);
        System.out.println("Output Base    : " + outputBaseStr);
        System.out.println("K              : " + k);
        System.out.println("Max Iterations : " + maxIterations);
        System.out.println("Epsilon        : " + epsilon);
        System.out.println("Init Method    : K-Means++ (seed=" + RANDOM_SEED + ")");
        System.out.println("------------------------------------------------------------------------");

        FileSystem fs = FileSystem.get(baseConf);

        Path inputPath = new Path(inputPathStr);
        if (!fs.exists(inputPath)) {
            System.err.println("ERROR: Input file does not exist on HDFS: " + inputPathStr);
            return 1;
        }

        Path outputBase = new Path(outputBaseStr);
        if (fs.exists(outputBase)) {
            System.out.println("Removing existing HDFS directory: " + outputBaseStr);
            fs.delete(outputBase, true);
        }

        List<double[]> points = readPointsFromHdfs(fs, inputPath);
        System.out.println("Loaded " + points.size() + " points for K-Means++ initialization.");

        List<double[]> currentCentroids = initKMeansPlusPlus(points, k, RANDOM_SEED);
        long[] currentCounts = new long[k];
        String currentCentroidsPath = outputBaseStr + "/centroids/iter_0.txt";
        writeCentroids(fs, new Path(currentCentroidsPath), currentCentroids, null);
        System.out.println("Initial centroids saved to: " + currentCentroidsPath);

        List<String> historyRows = new ArrayList<>();
        boolean converged = false;
        int completedIterations = 0;

        for (int iter = 0; iter < maxIterations; iter++) {
            int iterNum = iter + 1;
            String iterOutStr = outputBaseStr + "/iter_" + iterNum;
            Path iterOutPath = new Path(iterOutStr);

            Configuration conf = new Configuration(baseConf);
            conf.set("kmeans.centroids.path", currentCentroidsPath);

            Job job = Job.getInstance(conf, "PhoneKMeans-Iter-" + iterNum);
            job.setJarByClass(KMeansDriver.class);

            job.setMapperClass(KMeansMapper.class);
            job.setCombinerClass(KMeansCombiner.class);
            job.setReducerClass(KMeansReducer.class);
            job.setNumReduceTasks(1);

            job.setMapOutputKeyClass(IntWritable.class);
            job.setMapOutputValueClass(Text.class);
            job.setOutputKeyClass(IntWritable.class);
            job.setOutputValueClass(Text.class);

            job.setInputFormatClass(TextInputFormat.class);
            job.setOutputFormatClass(TextOutputFormat.class);

            FileInputFormat.addInputPath(job, inputPath);
            FileOutputFormat.setOutputPath(job, iterOutPath);

            boolean ok = job.waitForCompletion(true);
            if (!ok) {
                System.err.println("ERROR: MapReduce iteration " + iterNum + " failed!");
                return 1;
            }

            long totalPoints = job.getCounters()
                    .findCounter(KMeansMapper.KMeansCounters.TOTAL_POINTS).getValue();
            long sseScaled = job.getCounters()
                    .findCounter(KMeansMapper.KMeansCounters.SSE_SCALED).getValue();
            double sse = sseScaled / KMeansMapper.SSE_SCALE_FACTOR;

            long[] newCounts = new long[k];
            Map<Integer, double[]> updatedMap = readReducerCentroids(fs, iterOutPath, newCounts);

            double maxShift = 0.0;
            List<double[]> nextCentroids = new ArrayList<>(k);
            for (int c = 0; c < k; c++) {
                double[] oldCenter = currentCentroids.get(c);
                double[] newCenter = updatedMap.get(c);
                if (newCenter == null) {
                    System.out.println("WARN: Cluster " + c + " is empty at iteration " + iterNum
                            + "; keeping previous centroid.");
                    nextCentroids.add(Arrays.copyOf(oldCenter, oldCenter.length));
                    newCounts[c] = 0L;
                } else {
                    double shift = Math.sqrt(KMeansMapper.squaredDistance(oldCenter, newCenter));
                    if (shift > maxShift) {
                        maxShift = shift;
                    }
                    nextCentroids.add(newCenter);
                }
            }

            currentCentroids = nextCentroids;
            currentCounts = newCounts;
            currentCentroidsPath = outputBaseStr + "/centroids/iter_" + iterNum + ".txt";
            writeCentroids(fs, new Path(currentCentroidsPath), currentCentroids, currentCounts);

            completedIterations = iterNum;
            String histLine = String.format(Locale.US, "%d,%.6f,%.6f", iterNum, sse, maxShift);
            historyRows.add(histLine);

            System.out.printf(Locale.US,
                    "[Iter %2d/%d] total_points=%d | SSE=%.6f | max_shift=%.6f | counts=%s%n",
                    iterNum, maxIterations, totalPoints, sse, maxShift, Arrays.toString(currentCounts));

            if (maxShift < epsilon) {
                converged = true;
                System.out.println("CONVERGED at iteration " + iterNum
                        + " (max_shift < " + epsilon + ").");
                break;
            }
        }

        if (!converged) {
            System.out.println("Reached max iterations (" + maxIterations + ").");
        }

        // Sort final centroids ascending by price_vnd (dimension 0)
        List<Integer> order = new ArrayList<>(k);
        for (int c = 0; c < k; c++) {
            order.add(c);
        }
        final List<double[]> centroidsForSort = currentCentroids;
        order.sort(Comparator.comparingDouble(idx -> centroidsForSort.get(idx)[0]));

        List<double[]> sortedCentroids = new ArrayList<>(k);
        long[] sortedCounts = new long[k];
        for (int newId = 0; newId < k; newId++) {
            int oldId = order.get(newId);
            sortedCentroids.add(currentCentroids.get(oldId));
            sortedCounts[newId] = currentCounts[oldId];
        }

        String finalCentroidsPathStr = outputBaseStr + "/final_centroids.txt";
        writeCentroids(fs, new Path(finalCentroidsPathStr), sortedCentroids, sortedCounts);

        String historyPathStr = outputBaseStr + "/history.csv";
        writeHistory(fs, new Path(historyPathStr), historyRows);

        // Final MapReduce assignment job
        String finalAssignDirStr = outputBaseStr + "/final_assignments";
        Configuration assignConf = new Configuration(baseConf);
        assignConf.set("kmeans.centroids.path", finalCentroidsPathStr);

        Job assignJob = Job.getInstance(assignConf, "PhoneKMeans-FinalAssign");
        assignJob.setJarByClass(KMeansDriver.class);

        assignJob.setMapperClass(AssignMapper.class);
        assignJob.setReducerClass(AssignReducer.class);
        assignJob.setNumReduceTasks(1);

        assignJob.setMapOutputKeyClass(LongWritable.class);
        assignJob.setMapOutputValueClass(Text.class);
        assignJob.setOutputKeyClass(IntWritable.class);
        assignJob.setOutputValueClass(Text.class);

        assignJob.setInputFormatClass(TextInputFormat.class);
        assignJob.setOutputFormatClass(TextOutputFormat.class);

        FileInputFormat.addInputPath(assignJob, inputPath);
        FileOutputFormat.setOutputPath(assignJob, new Path(finalAssignDirStr));

        boolean assignOk = assignJob.waitForCompletion(true);
        if (!assignOk) {
            System.err.println("ERROR: Final assignment job failed!");
            return 1;
        }

        System.out.println("========================================================================");
        System.out.println("FINAL CENTROIDS (SORTED BY price_vnd ASCENDING)");
        System.out.println("========================================================================");
        for (int i = 0; i < sortedCentroids.size(); i++) {
            System.out.printf(Locale.US, "Cluster %d (n=%3d): %s%n",
                    i, sortedCounts[i], formatVector(sortedCentroids.get(i)));
        }
        System.out.println("Iterations run    : " + completedIterations + " (converged=" + converged + ")");
        System.out.println("Final centroids   : " + finalCentroidsPathStr);
        System.out.println("History CSV       : " + historyPathStr);
        System.out.println("Final assignments : " + finalAssignDirStr + "/part-r-00000");
        System.out.println("========================================================================");
        return 0;
    }

    public static void main(String[] args) throws Exception {
        int exitCode = ToolRunner.run(new Configuration(), new KMeansDriver(), args);
        System.exit(exitCode);
    }
}
